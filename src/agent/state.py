from __future__ import annotations

from typing import TypedDict

from src.models.action import Action, ActionRecord
from src.models.observation import Observation
from src.models.result import StepLog


class AgentState(TypedDict):
    """LangGraph state that flows through every node."""

    task: str
    task_steps: list[str]
    page_url: str
    page_title: str
    observation: Observation | None
    reasoning: str
    current_plan: str
    chosen_action: Action | None
    action_history: list[ActionRecord]
    step_logs: list[StepLog]
    extracted_data: dict
    final_response: str | None
    attempt_count: int
    max_steps: int
    verify_error: str | None
    status: str
    previous_url: str
