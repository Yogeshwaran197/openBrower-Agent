from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from playwright.async_api import (
    Browser,
    BrowserContext,
    CDPSession,
    Page,
    async_playwright,
)

from src.config import Settings

logger = logging.getLogger(__name__)

# callback(image_b64, metadata) may be sync or async.
ScreencastCallback = Callable[[str, dict], Awaitable[None] | None]


def _schedule(coro: Awaitable[Any]) -> None:
    """Run a coroutine from a sync event handler, if a loop is running."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        coro.close()
        return
    loop.create_task(coro)


class BrowserEngine:
    """Manages the Playwright browser lifecycle.

    Responsibilities:
    - Launch and close browser
    - Provide page access for observer and executor
    - Handle timeouts and basic error recovery
    - Optionally stream the active page's screen for a live view
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._playwright: Any = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        # The most recently created page; the live view follows this one so a
        # new tab shows up in the stream even if the agent keeps acting on the
        # original page.
        self._active_page: Page | None = None
        self._cdp: CDPSession | None = None
        self._screencast_callback: ScreencastCallback | None = None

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
        self._context.on("page", self._on_new_page)
        self._page = await self._context.new_page()
        self._page.set_default_timeout(self._settings.browser_timeout)
        self._active_page = self._page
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

    @property
    def active_page(self) -> Page | None:
        """Most recently created page (used by the live view)."""
        return self._active_page or self._page

    # ---- Live view (CDP screencast) ----

    async def start_screencast(self, callback: ScreencastCallback) -> None:
        """Stream JPEG frames of the active page to ``callback``.

        No-op unless ``browser_live_view`` is enabled. Never raises: a failed
        screencast only disables the live view, it never breaks the agent.
        """
        if not self._settings.browser_live_view:
            return
        self._screencast_callback = callback
        await self._start_screencast_for_active_page()

    async def _start_screencast_for_active_page(self) -> None:
        page = self._active_page or self._page
        if self._screencast_callback is None or page is None or self._context is None:
            return

        await self._detach_cdp_session()
        try:
            cdp = await self._context.new_cdp_session(page)
            cdp.on("Page.screencastFrame", self._on_screencast_frame)
            await cdp.send(
                "Page.startScreencast",
                {
                    "format": "jpeg",
                    "quality": self._settings.browser_screencast_quality,
                    "maxWidth": 1280,
                    "maxHeight": 720,
                    "everyNthFrame": 1,
                },
            )
        except Exception as e:
            # Live view is best-effort: never break the agent over a screencast.
            logger.warning("Live view unavailable (screencast failed): %s", e)
            self._cdp = None
            return
        self._cdp = cdp

    def _on_screencast_frame(self, frame: dict[str, Any]) -> None:
        """Sync CDP handler: ack the frame and forward it asynchronously."""
        _schedule(self._handle_screencast_frame(frame))

    async def _handle_screencast_frame(self, frame: dict[str, Any]) -> None:
        cdp = self._cdp
        if cdp is None:
            return
        # Frames stall until acknowledged, so ack before doing anything else.
        # The session may already be detached, so failure here is ignored.
        with contextlib.suppress(Exception):
            await cdp.send(
                "Page.screencastFrameAck", {"sessionId": frame["sessionId"]}
            )

        callback = self._screencast_callback
        if callback is None:
            return
        try:
            result = callback(frame.get("data", ""), frame.get("metadata", {}))
            if asyncio.iscoroutine(result):
                await result
        except Exception as e:
            # A bad frame must not kill the run.
            logger.debug("Live view frame callback failed: %s", e)

    async def stop_screencast(self) -> None:
        """Stop streaming and forget the callback. Safe to call repeatedly."""
        await self._detach_cdp_session()
        self._screencast_callback = None

    async def _detach_cdp_session(self) -> None:
        cdp, self._cdp = self._cdp, None
        if cdp is None:
            return
        with contextlib.suppress(Exception):
            await cdp.send("Page.stopScreencast")
        with contextlib.suppress(Exception):
            await cdp.detach()

    def _on_new_page(self, page: Page) -> None:
        """Follow new tabs: point the live view at the most recent page."""
        self._active_page = page
        if self._screencast_callback is None:
            return
        _schedule(self._start_screencast_for_active_page())

    async def close(self) -> None:
        """Shut down browser and Playwright.

        Tolerant of the user closing the visible browser window mid-task: in
        that case the Playwright connection is already gone and teardown is a
        no-op rather than an error.
        """
        await self.stop_screencast()
        with contextlib.suppress(Exception):
            if self._context:
                await self._context.close()
        with contextlib.suppress(Exception):
            if self._browser and self._browser.is_connected():
                await self._browser.close()
        with contextlib.suppress(Exception):
            if self._playwright:
                await self._playwright.stop()

    async def __aenter__(self) -> BrowserEngine:
        await self.start()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()
