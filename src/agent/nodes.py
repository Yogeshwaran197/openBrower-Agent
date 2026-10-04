from __future__ import annotations

import json
import string
import time
from collections.abc import Callable

from langchain_core.messages import HumanMessage, SystemMessage

from src.agent.state import AgentState
from src.browser.engine import BrowserEngine
from src.browser.executor import execute_action, verify_action
from src.browser.observer import observe
from src.llm.client import LLMClient
from src.llm.prompts import (
    DECOMPOSE_SYSTEM,
    DECOMPOSE_USER,
    EXTRACT_SYSTEM,
    EXTRACT_USER,
    REASON_SYSTEM,
    REASON_USER,
)
from src.models.action import Action, ActionRecord, ActionType
from src.models.observation import Observation
from src.models.result import ExtractionResult, StepLog
from src.models.task import TaskDecomposition


def _format_history(history: list) -> str:
    if not history:
        return "No actions taken yet."
    lines = []
    for i, record in enumerate(history, 1):
        status = "SUCCESS" if record.success else "FAILED"
        lines.append(
            f"{i}. [{status}] {record.action.type.value}: {record.action.reasoning}"
        )
        if record.error:
            lines.append(f"   Error: {record.error}")
    return "\n".join(lines)


def _obs_to_str(obs: Observation | None) -> str:
    """Build the text representation of an observation for LLM prompts.

    Prefers the ARIA snapshot; appends the page's visible text when present,
    since JS-rendered pages often have thin accessibility trees.
    """
    if not obs:
        return ""
    parts: list[str] = []
    if obs.accessibility_tree and obs.accessibility_tree.get("snapshot"):
        parts.append(obs.accessibility_tree["snapshot"])
    if obs.cleaned_html:
        parts.append(obs.cleaned_html)
    return "\n\n".join(parts)


class _SafeDict(dict):
    """Format mapping that leaves unknown placeholders untouched."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def safe_format(template: str, **kwargs: object) -> str:
    """str.format that tolerates stray braces in page content.

    Page text frequently contains '{' and '}' which crash plain .format().
    """
    return string.Formatter().vformat(template, (), _SafeDict(**kwargs))


def create_nodes(
    llm: LLMClient, engine: BrowserEngine
) -> dict[str, Callable]:
    """Factory: returns all node functions with dependencies closed over."""

    async def initialize(state: AgentState) -> dict:
        structured_llm = llm.with_structured_output(TaskDecomposition)
        decomposition = await structured_llm.ainvoke(
            [
                SystemMessage(content=DECOMPOSE_SYSTEM),
                # safe_format tolerates '{' / '}' inside the user's task text.
                HumanMessage(content=safe_format(DECOMPOSE_USER, task=state["task"])),
            ]
        )
        await engine.start()
        return {
            "task_steps": decomposition.steps,
            "status": "in_progress",
            "attempt_count": 0,
            "action_history": [],
            "step_logs": [],
            "extracted_data": {},
            "verify_error": None,
            "page_url": "",
            "page_title": "",
            "observation": None,
            "reasoning": "",
            "current_plan": "",
            "chosen_action": None,
            "final_response": None,
            "previous_url": "",
        }

    async def observe_page(state: AgentState) -> dict:
        page = engine.page
        observation = await observe(page)
        return {
            "observation": observation,
            "page_url": observation.url,
            "page_title": observation.title,
        }

    async def reason(state: AgentState) -> dict:
        obs = state.get("observation")
        obs_str = _obs_to_str(obs)
        if not obs_str.strip():
            obs_str = "No observation available."

        history_str = _format_history(state.get("action_history", []))

        user_prompt = safe_format(
            REASON_USER,
            task=state["task"],
            sub_steps="\n".join(f"- {s}" for s in state.get("task_steps", [])),
            url=state.get("page_url", "unknown"),
            title=state.get("page_title", "unknown"),
            observation=obs_str[:4000],
            history=history_str,
            verify_error=state.get("verify_error") or "None",
        )

        structured_llm = llm.with_structured_output(Action)
        action = await structured_llm.ainvoke(
            [
                SystemMessage(content=REASON_SYSTEM),
                HumanMessage(content=user_prompt),
            ]
        )
        return {
            "chosen_action": action,
            "reasoning": action.reasoning,
            "current_plan": f"Will {action.type.value}: {action.reasoning}",
        }

    async def act(state: AgentState) -> dict:
        page = engine.page
        action: Action | None = state.get("chosen_action")
        if not action:
            return {"verify_error": "No action chosen."}

        obs_before = await observe(page)
        dom_before = _obs_to_str(obs_before)

        # Every action (including the first NAVIGATE) goes through execute_action
        # so a failure becomes a verify_error the agent can react to, rather than
        # an exception that aborts the whole run.
        success, error = await execute_action(page, action)

        # Handle extraction: use LLM to pull structured data from the page
        extracted = dict(state.get("extracted_data", {}))
        if action.type == ActionType.EXTRACT and success:
            try:
                # Give JS-rendered content a moment to paint before capturing,
                # otherwise the snapshot is captured while the page is still blank.
                await page.wait_for_timeout(2000)
                obs_current = await observe(page)
                obs_text = _obs_to_str(obs_current)
                if not obs_text.strip():
                    raise ValueError(
                        "Page snapshot is empty; the page may not have rendered."
                    )
                fields = action.extract_fields or ["data"]

                # Handle metadata fields directly from the page
                if "title" in fields:
                    extracted["title"] = obs_current.title
                    fields = [f for f in fields if f != "title"]
                if "url" in fields:
                    extracted["url"] = page.url
                    fields = [f for f in fields if f != "url"]

                # Use LLM for remaining non-metadata fields
                if fields:
                    structured_llm = llm.with_structured_output(ExtractionResult)
                    extract_prompt = safe_format(
                        EXTRACT_USER,
                        title=obs_current.title,
                        url=obs_current.url,
                        observation=obs_text[:8000],
                        fields=", ".join(fields),
                    )
                    result = await structured_llm.ainvoke(
                        [
                            SystemMessage(content=EXTRACT_SYSTEM),
                            HumanMessage(content=extract_prompt),
                        ]
                    )
                    # Parse the JSON string from the result
                    raw = result.data.strip()
                    # Strip markdown code fences if present
                    if raw.startswith("```"):
                        raw = raw.split("\n", 1)[-1]
                        if raw.endswith("```"):
                            raw = raw[:-3]
                        raw = raw.strip()
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        extracted["products"] = parsed
                    elif isinstance(parsed, dict):
                        # Keep only non-null values, and keep previously
                        # extracted values over fresh nulls.
                        merged = False
                        missing: list[str] = []
                        for key, val in parsed.items():
                            if val is None:
                                missing.append(key)
                                continue
                            extracted[key] = val
                            merged = True
                        if not merged:
                            # Treat a fully-null result as a failed action so the
                            # agent retries (e.g. scrolls or waits for render)
                            # instead of completing with null values.
                            raise ValueError(
                                "Fields not found on page: "
                                f"{', '.join(missing) or 'unknown'}. "
                                "The page may need scrolling or more render time."
                            )
                    else:
                        extracted["raw"] = raw
            except Exception as e:
                error = f"Extraction failed: {e}"
                success = False

        obs_after = await observe(page)
        dom_after = _obs_to_str(obs_after)

        verify_result = await verify_action(
            page, action, dom_before, dom_after, state.get("previous_url", "")
        )

        final_success = success and verify_result.success
        final_error = error or verify_result.error

        step_log = StepLog(
            step=state.get("attempt_count", 0) + 1,
            observation_summary=f"URL: {obs_after.url}, Title: {obs_after.title}",
            reasoning=action.reasoning,
            action_taken=f"{action.type.value}: target={action.target}, value={action.value}",
            verify_result=f"{'Success' if final_success else 'Failed'}: {final_error or 'OK'}",
            timestamp=time.time(),
        )

        record = ActionRecord(
            action=action,
            dom_before=dom_before[:1000],
            dom_after=dom_after[:1000],
            success=final_success,
            error=final_error,
            timestamp=time.time(),
        )

        history = list(state.get("action_history", []))
        history.append(record)
        logs = list(state.get("step_logs", []))
        logs.append(step_log)

        return {
            "action_history": history,
            "step_logs": logs,
            "attempt_count": state.get("attempt_count", 0) + 1,
            "previous_url": state.get("page_url", ""),
            "verify_error": None if final_success else final_error,
            "extracted_data": extracted,
        }

    async def respond(state: AgentState) -> dict:
        action = state.get("chosen_action")
        if action and action.type == ActionType.FAIL:
            status = "failed"
            final = action.value or "Task failed without explanation."
        elif action and action.type == ActionType.DONE:
            status = "completed"
            final = action.value or "Task completed."
        else:
            status = "completed" if not state.get("verify_error") else "failed"
            max_steps = state.get("max_steps", 10)
            final = (
                f"Max steps reached. Last state: {state.get('verify_error') or 'OK'}"
                if state.get("attempt_count", 0) >= max_steps
                else "Task completed."
            )
        return {
            "status": status,
            "final_response": final,
            "extracted_data": state.get("extracted_data", {}),
        }

    return {
        "initialize": initialize,
        "observe": observe_page,
        "reason": reason,
        "act": act,
        "respond": respond,
    }


def should_continue(state: AgentState) -> str:
    action = state.get("chosen_action")
    if not action:
        return "respond"
    if action.type in (ActionType.DONE, ActionType.FAIL):
        return "respond"
    max_steps = state.get("max_steps", 10)
    if state.get("verify_error"):
        if state.get("attempt_count", 0) >= max_steps:
            return "respond"
        return "reason"
    if state.get("attempt_count", 0) >= max_steps:
        return "respond"
    return "observe"
