# browser.py

from __future__ import annotations

from playwright.async_api import async_playwright, Browser, Page, Playwright
from config import (
    PLAYWRIGHT_TIMEOUT,
    PLAYWRIGHT_WAIT_STATE,
    MAX_CONCURRENT_PAGES
)
import asyncio
from typing import Any


# ─────────────────────────────────────────
# Shared browser instance
# One browser for the entire session
# Not a new browser per query
# ─────────────────────────────────────────

_browser: Browser | None = None
_semaphore: asyncio.Semaphore | None = None
_playwright: Playwright | None = None


async def start_browser() -> None:
    """
    Launch Playwright browser once at bot startup.
    Call this in main.py before bot starts polling.
    """
    global _browser, _semaphore, _playwright

    try:
        print("🌐 Launching browser...")
        _playwright = await async_playwright().start()

        _browser = await _playwright.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",   # prevent memory issues
                "--disable-gpu",
            ]
        )

        # Semaphore limits concurrent pages to MAX_CONCURRENT_PAGES
        _semaphore = asyncio.Semaphore(MAX_CONCURRENT_PAGES)

        print("✅ Browser ready")
    except Exception as e:
        print(f"❌ Failed to start browser: {e}")
        raise


async def stop_browser() -> None:
    """
    Close browser cleanly at bot shutdown.
    Call this when bot stops.
    """
    global _browser, _playwright

    try:
        if _browser:
            await _browser.close()
            print("🛑 Browser closed")
    except Exception as e:
        print(f"⚠️  Error closing browser: {e}")

    try:
        if _playwright:
            await _playwright.stop()
    except Exception as e:
        print(f"⚠️  Error stopping playwright: {e}")


async def get_page() -> Page:
    """
    Opens a new page in the shared browser.
    Applies default timeout and viewport.
    """
    if not _browser:
        raise RuntimeError(
            "Browser not started. Call start_browser() first."
        )

    try:
        page = await _browser.new_page(
            viewport={"width": 1280, "height": 800},
        )

        page.set_default_timeout(PLAYWRIGHT_TIMEOUT)
        return page
    except Exception as e:
        print(f"❌ Failed to create new page: {e}")
        raise


async def safe_goto(page: Page, url: str) -> bool:
    """
    Navigate safely — navigate via click-based method
    to properly handle SPA route navigation.
    Uses page interactions instead of direct URL goto.
    """
    from config import TARGET_URL

    try:
        if url != TARGET_URL and url.startswith(TARGET_URL):
            base = TARGET_URL.rstrip("/")
            path = url.replace(base, "") or "/"

            await page.goto(
                TARGET_URL,
                wait_until="networkidle",
                timeout=PLAYWRIGHT_TIMEOUT
            )
            await page.wait_for_timeout(1000)
            
            try:
                slug = path.strip("/").split("/")[-1]
                selector = (
                    f"a[href='{path}'], "
                    f"a[href='{url}'], "
                    f"a[href*='{slug}']"
                )
                element = await page.query_selector(selector)
                
                if element:
                    await element.click()
                    await page.wait_for_timeout(2000)
                    return True
            except Exception:
                pass
            
            # Fallback to direct goto if click fails
            await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=PLAYWRIGHT_TIMEOUT
            )
            await page.wait_for_timeout(2000)
        else:
            # Navigate to homepage/main URL
            await page.goto(
                url,
                wait_until="networkidle",
                timeout=PLAYWRIGHT_TIMEOUT
            )
            await page.wait_for_timeout(1000)

        return True

    except Exception as e:
        print(f"❌ Failed to navigate to {url}: {e}")
        return False


async def close_page(page: Page | None) -> None:
    """
    Close a page after use.
    Always call this after get_page() is done.
    """
    if page is None:
        return
    try:
        await page.close()
    except Exception:
        pass


# ─────────────────────────────────────────
# Semaphore context manager
# Limits parallel pages to MAX_CONCURRENT_PAGES
# ─────────────────────────────────────────

class BrowserPage:
    """
    Context manager for safe page usage with semaphore.

    Usage:
        async with BrowserPage() as page:
            await safe_goto(page, url)
            tree = await page.accessibility.snapshot()
    """

    def __init__(self) -> None:
        self.page: Page | None = None

    async def __aenter__(self) -> Page:
        if _semaphore is None:
            raise RuntimeError(
                "Semaphore not initialized. Call start_browser() first."
            )
        await _semaphore.acquire()
        self.page = await get_page()
        return self.page

    async def __aexit__(
        self, 
        exc_type: Any, 
        exc_val: Any, 
        exc_tb: Any
    ) -> None:
        if _semaphore is None:
            raise RuntimeError("Semaphore not initialized.")
        await close_page(self.page)
        _semaphore.release()
