from __future__ import annotations

import asyncio
import json
import sys

from src.agent.graph import build_graph
from src.browser.engine import BrowserEngine
from src.config import load_settings
from src.llm.client import LLMClient
from src.models.result import AgentResponse


async def run_agent(task: str) -> AgentResponse:
    """Run the browser agent on a single task."""
    settings = load_settings()

    if not settings.groq_api_key:
        print(
            "Error: GROQ_API_KEY not set. Create a .env file with:\n"
            "  GROQ_API_KEY=gsk_...",
            file=sys.stderr,
        )
        sys.exit(1)

    llm = LLMClient(settings)
    engine = BrowserEngine(settings)

    graph = build_graph(llm, engine)

    initial_state = {
        "task": task,
        "task_steps": [],
        "page_url": "",
        "page_title": "",
        "observation": None,
        "reasoning": "",
        "current_plan": "",
        "chosen_action": None,
        "action_history": [],
        "step_logs": [],
        "extracted_data": {},
        "final_response": None,
        "attempt_count": 0,
        "max_steps": settings.max_steps,
        "verify_error": None,
        "status": "pending",
        "previous_url": "",
    }

    try:
        print(f"\n{'='*60}")
        print(f"TASK: {task}")
        print(f"{'='*60}\n")

        final_state = None
        async for event in graph.astream(initial_state):
            for node_name, node_output in event.items():
                if node_name == "observe" and node_output:
                    obs = node_output.get("observation")
                    if obs:
                        print(f"  Page: {obs.title} ({obs.url})")

                if node_name == "reason" and node_output:
                    reasoning = node_output.get("reasoning", "")
                    action = node_output.get("chosen_action")
                    step_num = (
                        final_state.get("attempt_count", 0) if final_state else "?"
                    )
                    if action:
                        print(f"[Step {step_num}]")
                        print(f"  Reasoning: {reasoning}")
                        print(f"  Action: {action.type.value}")
                        if action.target:
                            print(f"  Target: {action.target}")
                        if action.value:
                            val_display = (
                                action.value[:80] + "..."
                                if len(action.value) > 80
                                else action.value
                            )
                            print(f"  Value: {val_display}")
                        print()

                if node_name == "act" and node_output:
                    logs = node_output.get("step_logs", [])
                    if logs:
                        last_log = logs[-1]
                        print(f"  Verify: {last_log.verify_result}")
                        print()

                if node_output and isinstance(node_output, dict):
                    final_state = final_state or {}
                    final_state.update(node_output)

        response = AgentResponse(
            status=final_state.get("status", "completed") if final_state else "completed",
            task=task,
            extracted_data=final_state.get("extracted_data", {}) if final_state else {},
            final_response=final_state.get("final_response", "Done") if final_state else "Done",
            reasoning_trace=final_state.get("step_logs", []) if final_state else [],
            total_steps=final_state.get("attempt_count", 0) if final_state else 0,
        )

        print(f"\n{'='*60}")
        print(f"STATUS: {response.status.upper()}")
        print(f"STEPS: {response.total_steps}")
        print(f"RESULT: {response.final_response}")
        if response.extracted_data:
            print(f"DATA: {json.dumps(response.extracted_data, indent=2)}")
        print(f"{'='*60}\n")

        return response

    finally:
        await engine.close()


def cli() -> None:
    """CLI entry point."""
    if len(sys.argv) < 2:
        print("Usage: python -m src.main \"<task description>\"")
        sys.exit(1)

    task = sys.argv[1]
    asyncio.run(run_agent(task))


if __name__ == "__main__":
    cli()
