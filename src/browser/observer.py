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


async def observe(page: Page) -> Observation:
    """Capture page state using Playwright's aria_snapshot().

    This is the primary observation strategy for Phase 1.
    Returns an Observation with the accessibility snapshot serialized for LLM context.
    """
    snapshot = await page.locator("body").aria_snapshot()
    element_count = _count_interactive_elements(snapshot)

    return Observation(
        url=page.url,
        title=await page.title(),
        accessibility_tree={"snapshot": snapshot},
        cleaned_html=None,
        screenshot_b64=None,
        timestamp=time.time(),
        element_count=element_count,
    )
