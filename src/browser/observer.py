from __future__ import annotations

import time

from playwright.async_api import Page

from src.models.observation import Observation


def _count_interactive_elements(snapshot: str) -> int:
    """Count interactive elements in an ARIA snapshot string."""
    interactive_prefixes = [
        "- button",
        "- link",
        "- textbox",
        "- combobox",
        "- checkbox",
        "- radio",
        "- slider",
        "- tab",
        "- menuitem",
        "- option",
        "- searchbox",
        "- spinbutton",
        "- switch",
    ]
    count = 0
    for line in snapshot.splitlines():
        stripped = line.strip()
        for prefix in interactive_prefixes:
            if stripped.startswith(prefix):
                count += 1
                break
    return count


# Below this many characters an ARIA snapshot is considered "sparse" and the
# page's visible text is also captured as a fallback for LLM prompts.
SPARSE_SNAPSHOT_CHARS = 200


async def observe(page: Page) -> Observation:
    """Capture page state using Playwright's aria_snapshot().

    This is the primary observation strategy for Phase 1.
    If the snapshot comes back thin (JS-rendered SPAs, canvas apps, or shadow
    DOM often produce sparse accessibility trees), the page's visible text is
    captured into cleaned_html as a fallback for LLM prompts.
    """
    try:
        snapshot = await page.locator("body").aria_snapshot()
    except Exception:
        snapshot = ""
    element_count = _count_interactive_elements(snapshot)

    visible_text: str | None = None
    if len(snapshot.strip()) < SPARSE_SNAPSHOT_CHARS:
        try:
            body_text = await page.locator("body").inner_text(timeout=5000)
            visible_text = body_text.strip() or None
        except Exception:
            visible_text = None

    return Observation(
        url=page.url,
        title=await page.title(),
        accessibility_tree={"snapshot": snapshot},
        cleaned_html=visible_text,
        screenshot_b64=None,
        timestamp=time.time(),
        element_count=element_count,
    )
