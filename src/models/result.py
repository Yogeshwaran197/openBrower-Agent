from pydantic import BaseModel, Field


class ExtractionResult(BaseModel):
    """Model for LLM extraction output.

    The LLM returns extracted data as a JSON string in the 'data' field.
    We parse it downstream. This works reliably with Groq's structured output.
    """

    data: str = Field(
        ...,
        description=(
            "Extracted data as a JSON-formatted string. "
            "Example: [{\"name\": \"Product A\", \"price\": \"Rs. 599\", \"rating\": \"4.1\"}]"
        ),
    )


class StepLog(BaseModel):
    """Structured log entry for a single reasoning step.

    Collected into action_history and returned as the full reasoning trace.
    """

    step: int
    observation_summary: str = Field(
        ...,
        description="Brief summary of what the agent observes on the page",
    )
    reasoning: str = Field(
        ...,
        description="LLM's reasoning about what to do next",
    )
    action_taken: str = Field(
        ...,
        description="Description of the action that was executed",
    )
    verify_result: str = Field(
        ...,
        description="Summary of verification outcome",
    )
    timestamp: float


class AgentResponse(BaseModel):
    """Final response returned when the agent completes or fails a task."""

    status: str = Field(
        ...,
        description="'completed' or 'failed'",
    )
    task: str
    extracted_data: dict = Field(
        default_factory=dict,
        description="Structured data extracted from the page(s)",
    )
    final_response: str = Field(
        ...,
        description="Human-readable summary of what was accomplished",
    )
    reasoning_trace: list[StepLog] = Field(
        default_factory=list,
        description="Full step-by-step reasoning log",
    )
    total_steps: int
