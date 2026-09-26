from __future__ import annotations

from playwright.async_api import Page

from src.models.action import Action, ActionType
from src.models.observation import VerifyChecks, VerifyResult


async def _find_element(page: Page, target: str):
    """Try to find an element using multiple locator strategies.

    Strategy order:
    1. CSS selector (if target looks like one)
    2. Accessible name (textbox, button, combobox)
    3. Label, placeholder, exact text
    4. Raw locator as last resort

    Raises ValueError if no element is found.
    """
    # If it looks like a CSS selector, try it first
    if any(c in target for c in "#.[]>:"):
        try:
            el = page.locator(target).first
            if await el.count() > 0:
                return el
        except Exception:
            pass

    # Try by accessible name (role + name)
    for role in ["textbox", "button", "combobox", "link", "tab"]:
        try:
            el = page.get_by_role(role, name=target).first
            if await el.count() > 0:
                return el
        except Exception:
            pass

    # Try by label
    try:
        el = page.get_by_label(target).first
        if await el.count() > 0:
            return el
    except Exception:
        pass

    # Try by placeholder
    try:
        el = page.get_by_placeholder(target).first
        if await el.count() > 0:
            return el
    except Exception:
        pass

    # Try by exact text
    try:
        el = page.get_by_text(target, exact=True).first
        if await el.count() > 0:
            return el
    except Exception:
        pass

    # Last resort: try the raw target as a locator
    el = page.locator(target).first
    if await el.count() > 0:
        return el

    raise ValueError(f"Element not found: {target}")


async def execute_action(page: Page, action: Action) -> tuple[bool, str | None]:
    """Execute a single action on the page.

    Returns (success, error_message).
    """
    try:
        if action.type == ActionType.NAVIGATE:
            await page.goto(action.value, wait_until="domcontentloaded")
            return True, None

        if action.type == ActionType.CLICK:
            el = await _find_element(page, action.target)
            await el.click()
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
            return True, None

        if action.type == ActionType.TYPE:
            el = await _find_element(page, action.target)
            await el.fill(action.value or "")
            return True, None

        if action.type == ActionType.SELECT:
            el = await _find_element(page, action.target)
            await el.select_option(action.value)
            return True, None

        if action.type == ActionType.SCROLL:
            direction = (action.value or "down").lower()
            delta = 500 if direction == "down" else -500
            await page.mouse.wheel(0, delta)
            await page.wait_for_timeout(500)
            return True, None

        if action.type == ActionType.EXTRACT:
            return True, None

        if action.type == ActionType.WAIT:
            try:
                el = await _find_element(page, action.target)
                await el.wait_for(state="visible", timeout=10000)
            except Exception:
                return False, f"Timeout waiting for element: {action.target}"
            return True, None

        if action.type in (ActionType.DONE, ActionType.FAIL):
            return True, None

        return False, f"Unknown action type: {action.type}"

    except Exception as e:
        return False, str(e)


async def verify_action(
    page: Page,
    action: Action,
    dom_before: str,
    dom_after: str,
    previous_url: str,
) -> VerifyResult:
    """Verify that an action had the expected effect."""
    checks = VerifyChecks()

    current_url = page.url
    checks.url_changed = current_url != previous_url
    checks.dom_changed = dom_before != dom_after

    try:
        # Only check for actual page errors, not overlays/cookie banners
        error_element = await page.query_selector(
            ".error-page, #error-page, [data-testid='error-page'], "
            "h1:text-is('Access Denied'), h1:text-is('Sorry')"
        )
        checks.error_visible = error_element is not None
    except Exception:
        checks.error_visible = False

    try:
        modal = await page.query_selector(
            "[role='dialog'], .modal, [aria-modal='true']"
        )
        checks.modal_opened = modal is not None
    except Exception:
        checks.modal_opened = False

    success = True
    error_msg = None

    if action.type == ActionType.NAVIGATE:
        if not checks.url_changed:
            success = False
            error_msg = f"URL did not change. Expected navigation to {action.value}"

    elif action.type == ActionType.CLICK:
        # Click succeeded if no exception was thrown
        # DOM changes may be async (JS rendering), so don't block on that
        pass

    elif action.type == ActionType.TYPE:
        try:
            el = await _find_element(page, action.target)
            actual_value = await el.input_value()
            if actual_value != (action.value or ""):
                success = False
                error_msg = (
                    f"Input value mismatch. Expected '{action.value}', "
                    f"got '{actual_value}'"
                )
        except Exception as e:
            success = False
            error_msg = f"Could not verify input value: {e}"

    elif action.type == ActionType.EXTRACT and (dom_after is None or dom_after == ""):
        success = False
        error_msg = "Extraction produced empty result"

    if checks.error_visible:
        success = False
        error_msg = "Error message detected on page after action"

    return VerifyResult(
        success=success,
        checks=checks,
        error=error_msg,
        expected_state=action.reasoning,
        actual_state=f"URL: {current_url}, DOM changed: {checks.dom_changed}",
    )
