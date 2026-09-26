"""Tests for action executor — using mocked Playwright objects."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.browser.executor import execute_action, verify_action
from src.models.action import Action, ActionType


def _make_mock_page():
    """Create a mock page where locator/role methods return a count=1 mock."""
    page = AsyncMock()
    page.url = "https://example.com"
    page.title = AsyncMock(return_value="Test Page")
    page.goto = AsyncMock()
    page.wait_for_load_state = AsyncMock()
    page.wait_for_timeout = AsyncMock()
    page.mouse.wheel = AsyncMock()
    page.query_selector = AsyncMock(return_value=None)

    # Shared mock for all locator strategies
    mock_el = AsyncMock()
    mock_el.count = AsyncMock(return_value=1)
    mock_el.first = mock_el
    mock_el.click = AsyncMock()
    mock_el.fill = AsyncMock()
    mock_el.select_option = AsyncMock()
    mock_el.input_value = AsyncMock(return_value="")
    mock_el.wait_for = AsyncMock()

    page.locator = MagicMock(return_value=mock_el)
    page.get_by_role = MagicMock(return_value=mock_el)
    page.get_by_label = MagicMock(return_value=mock_el)
    page.get_by_placeholder = MagicMock(return_value=mock_el)
    page.get_by_text = MagicMock(return_value=mock_el)

    return page, mock_el


class TestExecuteAction:
    @pytest.mark.asyncio
    async def test_navigate(self):
        page, _ = _make_mock_page()
        action = Action(
            type=ActionType.NAVIGATE,
            value="https://amazon.com",
            reasoning="Go to Amazon",
        )
        success, error = await execute_action(page, action)
        assert success is True
        assert error is None
        page.goto.assert_called_once()

    @pytest.mark.asyncio
    async def test_click(self):
        page, mock_el = _make_mock_page()
        action = Action(
            type=ActionType.CLICK,
            target="button#submit",
            reasoning="Click submit",
        )
        success, error = await execute_action(page, action)
        assert success is True
        assert error is None

    @pytest.mark.asyncio
    async def test_type(self):
        page, mock_el = _make_mock_page()
        action = Action(
            type=ActionType.TYPE,
            target="input[name='q']",
            value="wireless keyboard",
            reasoning="Enter search term",
        )
        success, error = await execute_action(page, action)
        assert success is True

    @pytest.mark.asyncio
    async def test_select(self):
        page, mock_el = _make_mock_page()
        action = Action(
            type=ActionType.SELECT,
            target="select#category",
            value="electronics",
            reasoning="Select category",
        )
        success, error = await execute_action(page, action)
        assert success is True

    @pytest.mark.asyncio
    async def test_scroll_down(self):
        page, _ = _make_mock_page()
        action = Action(
            type=ActionType.SCROLL,
            value="down",
            reasoning="Scroll down",
        )
        success, error = await execute_action(page, action)
        assert success is True
        page.mouse.wheel.assert_called_once_with(0, 500)

    @pytest.mark.asyncio
    async def test_scroll_up(self):
        page, _ = _make_mock_page()
        action = Action(
            type=ActionType.SCROLL,
            value="up",
            reasoning="Scroll up",
        )
        success, error = await execute_action(page, action)
        assert success is True
        page.mouse.wheel.assert_called_once_with(0, -500)

    @pytest.mark.asyncio
    async def test_wait_success(self):
        page, _ = _make_mock_page()
        action = Action(
            type=ActionType.WAIT,
            target="div.results",
            reasoning="Wait for results",
        )
        success, error = await execute_action(page, action)
        assert success is True

    @pytest.mark.asyncio
    async def test_wait_timeout(self):
        page, mock_el = _make_mock_page()
        # Make count return 0 so _find_element raises ValueError
        mock_el.count = AsyncMock(return_value=0)
        page.locator = MagicMock(return_value=mock_el)
        page.get_by_role = MagicMock(return_value=mock_el)
        page.get_by_label = MagicMock(return_value=mock_el)
        page.get_by_placeholder = MagicMock(return_value=mock_el)
        page.get_by_text = MagicMock(return_value=mock_el)

        action = Action(
            type=ActionType.WAIT,
            target="div.nonexistent",
            reasoning="Wait for something",
        )
        success, error = await execute_action(page, action)
        assert success is False

    @pytest.mark.asyncio
    async def test_done_action(self):
        page, _ = _make_mock_page()
        action = Action(
            type=ActionType.DONE,
            value="Task complete",
            reasoning="All steps finished",
        )
        success, error = await execute_action(page, action)
        assert success is True

    @pytest.mark.asyncio
    async def test_fail_action(self):
        page, _ = _make_mock_page()
        action = Action(
            type=ActionType.FAIL,
            value="Cannot find element",
            reasoning="Element not found",
        )
        success, error = await execute_action(page, action)
        assert success is True


class TestVerifyAction:
    @pytest.mark.asyncio
    async def test_navigate_verify_success(self):
        page, _ = _make_mock_page()
        page.url = "https://amazon.com"
        action = Action(
            type=ActionType.NAVIGATE,
            value="https://amazon.com",
            reasoning="Go to Amazon",
        )
        result = await verify_action(
            page, action, "old dom", "new dom", "https://example.com"
        )
        assert result.success is True
        assert result.checks.url_changed is True

    @pytest.mark.asyncio
    async def test_navigate_verify_failure(self):
        page, _ = _make_mock_page()
        page.url = "https://example.com"
        action = Action(
            type=ActionType.NAVIGATE,
            value="https://amazon.com",
            reasoning="Go to Amazon",
        )
        result = await verify_action(
            page, action, "old dom", "new dom", "https://example.com"
        )
        assert result.success is False
        assert "URL did not change" in result.error

    @pytest.mark.asyncio
    async def test_click_verify_no_change(self):
        """Click that doesn't change DOM/URL is still OK — JS may render async."""
        page, _ = _make_mock_page()
        page.url = "https://example.com"
        action = Action(
            type=ActionType.CLICK,
            target="button",
            reasoning="Click",
        )
        result = await verify_action(
            page, action, "same dom", "same dom", "https://example.com"
        )
        assert result.success is True

    @pytest.mark.asyncio
    async def test_type_verify_success(self):
        page, mock_el = _make_mock_page()
        page.url = "https://example.com"
        mock_el.input_value = AsyncMock(return_value="hello world")
        action = Action(
            type=ActionType.TYPE,
            target="input",
            value="hello world",
            reasoning="Type greeting",
        )
        result = await verify_action(
            page, action, "before", "after", "https://example.com"
        )
        assert result.success is True

    @pytest.mark.asyncio
    async def test_error_detected(self):
        page, _ = _make_mock_page()
        page.url = "https://example.com"
        page.query_selector = AsyncMock(return_value=True)
        action = Action(
            type=ActionType.CLICK,
            target="button",
            reasoning="Click",
        )
        result = await verify_action(
            page, action, "before", "after", "https://example.com"
        )
        assert result.success is False
        assert result.checks.error_visible is True
