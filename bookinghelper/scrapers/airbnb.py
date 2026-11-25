"""Scraper für die Airbnb-Suchergebnisse.

Airbnb rendert die Suchergebnisse als JSON in <script id="data-deferred-state-0"> mit.
Das ist deutlich stabiler als das Auslesen der sichtbaren Karten.
Airbnb sortiert nicht nach Preis; deshalb werden mehrere Seiten geladen und danach sortiert.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import re
import statistics
from typing import Any, Iterator
from urllib.parse import quote, urlencode

from playwright.async_api import Browser

from ..browser import new_context
from ..models import Listing, SearchParams
from ..parsing import parse_int, parse_number

log = logging.getLogger(__name__)

_STATE_RE = re.compile(
    r'<script[^>]*id="data-deferred-state-0"[^>]*>(.*?)</script>', re.S
)


def build_url(params: SearchParams, cursor: str | None = None) -> str:
    query: list[tuple[str, str]] = [
        ("checkin", params.checkin.isoformat()),
        ("checkout", params.checkout.isoformat()),
        ("adults", str(params.adults)),
        ("currency", params.currency),
        ("locale", "en"),
        ("price_filter_num_nights", str(params.nights)),
    ]
    if params.children:
        query.append(("children", str(params.children)))
    if not params.include_shared:
        # Nur ganze Unterkünfte und Hotelzimmer, keine Zimmer in fremden Wohnungen.
        query += [("room_types[]", "Entire home/apt"), ("room_types[]", "Hotel room")]
    if params.max_price_per_night:
        # Mit price_filter_num_nights gilt price_max bei Airbnb für den Gesamtpreis des Aufenthalts.
        query.append(("price_max", str(int(params.max_price_per_night * params.nights))))
    if cursor:
        query.append(("cursor", cursor))
    return f"https://www.airbnb.com/s/{quote(params.city)}/homes?{urlencode(query)}"


def _find_key(obj: Any, key: str) -> Iterator[Any]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from _find_key(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _find_key(v, key)


def extract_results(html: str) -> tuple[list[dict], list[str]]:
    """Gibt (Suchergebnisse, Seiten-Cursor) aus dem eingebetteten JSON zurück."""
    m = _STATE_RE.search(html)
    if not m:
        return [], []
    data = json.loads(m.group(1))
    for results in _find_key(data, "staysSearch"):
        inner = results.get("results") if isinstance(results, dict) else None
        if inner and "searchResults" in inner:
            cursors = (inner.get("paginationInfo") or {}).get("pageCursors") or []
            return inner["searchResults"], cursors
    return [], []


def _listing_id(result: dict) -> str | None:
    raw_id = (result.get("demandStayListing") or {}).get("id")
    if not raw_id:
        return None
    try:
        decoded = base64.b64decode(raw_id).decode()
        return decoded.rsplit(":", 1)[-1]
    except Exception:
        return raw_id if str(raw_id).isdigit() else None


def _price_and_qualifier(result: dict) -> tuple[str | None, str]:
    """Airbnb liefert den Preis in zwei Formaten (QualifiedDisplayPriceLine / OrderedDisplayPriceLine)."""
    line = ((result.get("structuredDisplayPrice") or {}).get("primaryLine")) or {}
    parts = [line] + list(line.get("orderedComponents") or [])
    price = qualifier = None
    for key in ("discountedPrice", "price", "originalPrice"):
        price = next((p[key] for p in parts if p.get(key)), None)
        if price:
            break
    qualifier = next((p["qualifier"] for p in parts if p.get("qualifier")), None)
    label = line.get("accessibilityLabel") or ""
    # Fallback: "Fr. 421 for 3 nights" bzw. "€372 for 4 nights, originally €420"
    return price or label or None, (qualifier or label).lower()


def parse_result(result: dict, params: SearchParams) -> Listing | None:
    price_text, qualifier = _price_and_qualifier(result)
    total = parse_number(price_text)
    if total is None:
        return None
    if "night" in qualifier and "nights" not in qualifier:  # Preis pro Nacht angezeigt
        total *= params.nights

    rating = review_count = None
    rating_text = result.get("avgRatingLocalized") or ""
    m = re.match(r"\s*(\d(?:[.,]\d+)?)\s*(?:\((\d[\d,.]*)\))?", rating_text)
    if m:
        stars = float(m.group(1).replace(",", "."))
        rating = round(stars * 2, 2)  # 5er- auf 10er-Skala
        review_count = parse_int(m.group(2)) if m.group(2) else None
    if review_count is None:
        m = re.search(r"([\d,.]+)\s+reviews?", result.get("avgRatingA11yLabel") or "", re.I)
        if m:
            review_count = parse_int(m.group(1))

    listing_id = _listing_id(result)
    url = ""
    if listing_id:
        q = urlencode(
            {
                "check_in": params.checkin.isoformat(),
                "check_out": params.checkout.isoformat(),
                "adults": params.adults,
                **({"children": params.children} if params.children else {}),
                "currency": params.currency,
            }
        )
        url = f"https://www.airbnb.com/rooms/{listing_id}?{q}"

    name = (
        ((result.get("nameLocalized") or {}).get("localizedStringWithTranslationPreference"))
        or result.get("subtitle")
        or result.get("title")
        or "Airbnb-Unterkunft"
    )
    coordinate = (((result.get("demandStayListing") or {}).get("location") or {}).get("coordinate")) or {}
    content = result.get("structuredContent") or {}
    beds = [x.get("body") for x in content.get("primaryLine") or [] if x.get("body")]

    return Listing(
        platform="Airbnb",
        name=name.strip(),
        url=url,
        total_price=total,
        currency=params.currency,
        nights=params.nights,
        rating=rating,
        rating_original=f"{rating / 2:.2f}/5" if rating is not None else None,
        review_count=review_count,
        kind=result.get("title"),
        location=result.get("eyebrowLocation"),
        details=", ".join(beds) or result.get("subtitle"),
        latitude=coordinate.get("latitude"),
        longitude=coordinate.get("longitude"),
    )


def is_shared(listing: Listing) -> bool:
    kind = (listing.kind or "").lower()
    if kind.startswith("shared room") or "hostel" in kind:
        return True
    # "Room in Barcelona" = Privatzimmer in einer bewohnten Wohnung (Hotelzimmer heissen anders)
    return kind.startswith("room in") and "hotel" not in kind and "hotel" not in listing.name.lower()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def add_distances(listings: list[Listing]) -> None:
    """Schätzt die Entfernung zum Zentrum über den Median aller Treffer-Koordinaten.

    Airbnb liefert kein Stadtzentrum mit; die Suche ist aber auf die Stadt zentriert,
    daher liegt der Median der Treffer in aller Regel nahe der Stadtmitte.
    """
    coords = [(l.latitude, l.longitude) for l in listings if l.latitude is not None and l.longitude is not None]
    if len(coords) < 5:
        return
    center_lat = statistics.median(c[0] for c in coords)
    center_lon = statistics.median(c[1] for c in coords)
    for l in listings:
        if l.latitude is not None and l.longitude is not None:
            l.distance_km = round(haversine_km(center_lat, center_lon, l.latitude, l.longitude), 2)


async def search(browser: Browser, params: SearchParams) -> list[Listing]:
    ctx = await new_context(browser)
    page = await ctx.new_page()
    results: list[Listing] = []
    seen: set[str] = set()
    cursors: list[str] = []
    try:
        for page_no in range(params.max_pages):
            cursor = cursors[page_no] if page_no and page_no < len(cursors) else None
            if page_no and not cursor:
                break
            url = build_url(params, cursor)
            log.info("Airbnb Seite %d: %s", page_no + 1, url)
            response = await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            html = (await response.text()) if response else await page.content()
            raw, page_cursors = extract_results(html)
            if not raw:
                # Fallback: nach dem Rendern nochmals im DOM nachsehen
                await page.wait_for_timeout(3000)
                raw, page_cursors = extract_results(await page.content())
            if not raw:
                if page_no == 0:
                    raise RuntimeError(
                        "Airbnb hat keine Ergebnisse geliefert (evtl. Bot-Schutz oder Stadt "
                        "nicht gefunden). Tipp: mit --sichtbar erneut versuchen."
                    )
                break
            cursors = cursors or page_cursors
            for r in raw:
                listing = parse_result(r, params)
                if listing and listing.url not in seen:
                    seen.add(listing.url)
                    results.append(listing)
            await asyncio.sleep(1.5)  # höflich bleiben
    finally:
        await ctx.close()
    add_distances(results)
    return results
