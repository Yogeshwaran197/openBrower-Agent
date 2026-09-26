from pydantic import BaseModel, Field


class TaskInput(BaseModel):
    """Raw user task input."""

    task: str = Field(
        ...,
        description=(
            "Plain-English task description, e.g. "
            "'Search Amazon for wireless keyboards under $30 and extract top 5 results'"
        ),
    )
    start_url: str | None = Field(
        None,
        description="Optional starting URL. If not provided, agent infers from task.",
    )


class TaskDecomposition(BaseModel):
    """LLM-generated decomposition of a task into ordered sub-steps."""

    steps: list[str] = Field(
        ...,
        description="Ordered list of sub-steps to complete the task",
    )
    target_domain: str = Field(
        default="",
        description="The primary website/domain the task operates on",
    )
    expected_output: str = Field(
        default="",
        description="Description of what the final extracted data should look like",
    )
