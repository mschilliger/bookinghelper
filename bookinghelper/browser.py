"""Gemeinsamer Playwright-Browser für alle Scraper."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from playwright.async_api import Browser, BrowserContext, async_playwright

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)


@asynccontextmanager
async def open_browser(headless: bool = True) -> AsyncIterator[Browser]:
    """Startet Chromium. Mit BOOKINGHELPER_CHROMIUM kann ein eigener Browser-Pfad gesetzt werden."""
    async with async_playwright() as p:
        executable = os.environ.get("BOOKINGHELPER_CHROMIUM") or None
        browser = await p.chromium.launch(headless=headless, executable_path=executable)
        try:
            yield browser
        finally:
            await browser.close()


async def new_context(browser: Browser) -> BrowserContext:
    ctx = await browser.new_context(
        locale="en-GB",
        user_agent=USER_AGENT,
        viewport={"width": 1366, "height": 900},
    )
    # Bilder, Schriften und Videos werden nicht gebraucht: spart Zeit und Bandbreite.
    await ctx.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in {"image", "media", "font"}
        else route.continue_(),
    )
    return ctx
