from pydantic import BaseModel, Field


class Observation(BaseModel):
    """Snapshot of the current page state.

    The accessibility tree is the primary observation for Phase 1.
    screenshot_b64 is reserved for Phase 2 vision integration.
    """

    url: str
    title: str
    accessibility_tree: dict | None = Field(
        None,
        description="Playwright accessibility snapshot as nested dict",
    )
    cleaned_html: str | None = Field(
        None,
        description="Fallback: pruned HTML if accessibility tree is sparse",
    )
    screenshot_b64: str | None = Field(
        None,
        description="Phase 2: base64-encoded screenshot for vision",
    )
    timestamp: float
    element_count: int = Field(
        0,
        description="Number of interactive elements detected",
    )


class VerifyChecks(BaseModel):
    """Individual verification signals checked after an action."""

    url_changed: bool | None = None
    url_matches_expected: bool | None = None
    dom_changed: bool | None = None
    element_appeared: str | None = None
    element_disappeared: str | None = None
    error_visible: bool | None = None
    modal_opened: bool | None = None
    loading_completed: bool | None = None


class VerifyResult(BaseModel):
    """Result of the verification step after an action."""

    success: bool
    checks: VerifyChecks
    error: str | None = Field(
        None,
        description="Human-readable failure reason if success is False",
    )
    expected_state: str | None = None
    actual_state: str | None = None
