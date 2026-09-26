"""Tests for DOM observer — using mocked Playwright pages."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.browser.observer import _count_interactive_elements, observe


def _make_mock_page(url, title, snapshot):
    """Create a mock page that returns a given aria_snapshot."""
    page = AsyncMock()
    page.url = url
    page.title = AsyncMock(return_value=title)

    # page.locator("body") returns a mock with .aria_snapshot()
    mock_locator = MagicMock()
    mock_locator.aria_snapshot = AsyncMock(return_value=snapshot)
    page.locator = MagicMock(return_value=mock_locator)

    return page


class TestCountInteractiveElements:
    def test_empty_snapshot(self):
        assert _count_interactive_elements("") == 0

    def test_single_button(self):
        snapshot = '- button "Submit"'
        assert _count_interactive_elements(snapshot) == 1

    def test_mixed_elements(self):
        snapshot = """\
- heading "Search Results" [level=1]
- textbox "Search"
- button "Submit"
- paragraph: Some text here
- link "Help"
"""
        assert _count_interactive_elements(snapshot) == 3

    def test_nested_elements(self):
        snapshot = """\
- list:
  - listitem:
    - link "Item 1"
    - link "Item 2"
"""
        assert _count_interactive_elements(snapshot) == 2

    def test_sparse_snapshot_fallback_trigger(self):
        snapshot = "- paragraph: Hello world"
        assert _count_interactive_elements(snapshot) < 3

    def test_combobox_counted(self):
        snapshot = '- combobox "Category"'
        assert _count_interactive_elements(snapshot) == 1

    def test_checkbox_counted(self):
        snapshot = '- checkbox "Accept terms"'
        assert _count_interactive_elements(snapshot) == 1


class TestObserve:
    @pytest.mark.asyncio
    async def test_observe_returns_observation(self):
        snapshot = '- heading "Example" [level=1]\n- link "Learn more"'
        page = _make_mock_page("https://example.com", "Example", snapshot)

        obs = await observe(page)

        assert obs.url == "https://example.com"
        assert obs.title == "Example"
        assert obs.accessibility_tree is not None
        assert "snapshot" in obs.accessibility_tree
        assert obs.element_count == 1  # only the link

    @pytest.mark.asyncio
    async def test_observe_counts_interactive_elements(self):
        snapshot = """\
- textbox "Search Amazon"
- button "Go"
- link "Cart"
"""
        page = _make_mock_page("https://amazon.com", "Amazon", snapshot)

        obs = await observe(page)

        assert obs.element_count == 3

    @pytest.mark.asyncio
    async def test_observe_empty_page(self):
        page = _make_mock_page("https://blank.com", "Blank", "")

        obs = await observe(page)

        assert obs.element_count == 0
        assert obs.accessibility_tree == {"snapshot": ""}
