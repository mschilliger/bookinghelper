"""Führt die Scraper parallel aus, filtert und sortiert die Ergebnisse."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from .browser import open_browser
from .models import Listing, SearchParams
from .scrapers import SCRAPERS

log = logging.getLogger(__name__)


@dataclass
class SearchOutcome:
    listings: list[Listing]
    errors: dict[str, str] = field(default_factory=dict)
    found_before_filter: dict[str, int] = field(default_factory=dict)


def apply_filters(listings: list[Listing], params: SearchParams) -> list[Listing]:
    out = []
    for l in listings:
        if params.min_rating is not None and (l.rating is None or l.rating < params.min_rating):
            continue
        if params.min_reviews and (l.review_count or 0) < params.min_reviews:
            continue
        if params.max_price_per_night is not None and l.price_per_night > params.max_price_per_night:
            continue
        if params.max_distance_km is not None and (l.distance_km is None or l.distance_km > params.max_distance_km):
            continue
        if not params.include_shared and SCRAPERS[l.platform.lower()].is_shared(l):
            continue
        out.append(l)
    out.sort(key=lambda l: (l.total_price, -(l.rating or 0)))
    # Pro Unterkunft nur das günstigste passende Angebot behalten.
    seen: set[str] = set()
    unique = []
    for l in out:
        key = f"{l.platform}|{l.url.split('?', 1)[0] or l.name}"
        if key not in seen:
            seen.add(key)
            unique.append(l)
    return unique


async def search_async(params: SearchParams, headless: bool = True) -> SearchOutcome:
    platforms = [p for p in params.platforms if p in SCRAPERS]
    if not platforms:
        raise ValueError(f"Unbekannte Plattform(en): {params.platforms}. Möglich: {list(SCRAPERS)}")

    async with open_browser(headless=headless) as browser:
        tasks = [SCRAPERS[p].search(browser, params) for p in platforms]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    outcome = SearchOutcome(listings=[])
    collected: list[Listing] = []
    for platform, result in zip(platforms, results):
        if isinstance(result, BaseException):
            log.warning("%s fehlgeschlagen: %s", platform, result)
            outcome.errors[platform] = str(result) or type(result).__name__
            continue
        outcome.found_before_filter[platform] = len(result)
        collected.extend(result)
    outcome.listings = apply_filters(collected, params)
    return outcome


def search(params: SearchParams, headless: bool = True) -> SearchOutcome:
    return asyncio.run(search_async(params, headless=headless))
