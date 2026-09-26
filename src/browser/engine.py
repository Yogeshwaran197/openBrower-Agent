from __future__ import annotations

from typing import Any

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from src.config import Settings


class BrowserEngine:
    """Manages the Playwright browser lifecycle.

    Responsibilities:
    - Launch and close browser
    - Provide page access for observer and executor
    - Handle timeouts and basic error recovery
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._playwright: Any = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    async def start(self) -> Page:
        """Launch browser and return the active page."""
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self._settings.browser_headless,
            slow_mo=self._settings.browser_slow_mo,
        )
        self._context = await self._browser.new_context(
            viewport={"width": 1280, "height": 720},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        self._page = await self._context.new_page()
        self._page.set_default_timeout(self._settings.browser_timeout)
        return self._page

    async def navigate(self, url: str) -> None:
        """Navigate the page to a URL."""
        if not self._page:
            raise RuntimeError("Browser not started. Call start() first.")
        await self._page.goto(url, wait_until="domcontentloaded")

    @property
    def page(self) -> Page:
        if not self._page:
            raise RuntimeError("Browser not started. Call start() first.")
        return self._page

    async def close(self) -> None:
        """Shut down browser and Playwright."""
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def __aenter__(self) -> BrowserEngine:
        await self.start()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()
