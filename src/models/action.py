from enum import StrEnum

from pydantic import BaseModel, Field


class ActionType(StrEnum):
    """Closed set of actions the agent can take in the browser."""

    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    SELECT = "select"
    SCROLL = "scroll"
    EXTRACT = "extract"
    WAIT = "wait"
    DONE = "done"
    FAIL = "fail"


class Action(BaseModel):
    """A single browser action chosen by the LLM.

    Every action carries a reasoning field so the decision is always explainable.
    """

    type: ActionType
    target: str | None = Field(
        None,
        description="CSS selector, aria-ref, or element description for where to act",
    )
    value: str | None = Field(
        None,
        description=(
            "Text to type, option value to select, URL to navigate to, "
            "or scroll direction (up/down)"
        ),
    )
    reasoning: str = Field(
        ...,
        description="One sentence explaining WHY this action is the right next step",
    )
    extract_fields: list[str] | None = Field(
        None,
        description="For EXTRACT action: list of field names to pull from the page",
    )


class ActionRecord(BaseModel):
    """Audit trail entry logged after each action execution."""

    action: Action
    dom_before: str
    dom_after: str
    success: bool
    error: str | None = None
    timestamp: float
