"""Scraper für die Booking.com-Suchergebnisse.

Booking sortiert serverseitig nach Preis (order=price) und kann grob nach Bewertung filtern
(nflt=review_score=60/70/80/90). Die genaue Mindestbewertung wird danach in Python geprüft.
"""

from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import urlencode, urlsplit, urlunsplit

from playwright.async_api import Browser

from ..browser import new_context
from ..models import Listing, SearchParams
from ..parsing import parse_int, parse_number

log = logging.getLogger(__name__)

BASE_URL = "https://www.booking.com/searchresults.en-gb.html"

# Liest pro Ergebniskarte die Rohtexte aus. Die Auswertung passiert in Python (testbar).
_EXTRACT_JS = """
() => Array.from(document.querySelectorAll('[data-testid="property-card"]')).map(card => {
  const t = id => { const el = card.querySelector(`[data-testid="${id}"]`); return el ? el.innerText : null; };
  const prices = Array.from(card.querySelectorAll('[data-testid="price-and-discounted-price"]')).map(e => e.innerText);
  const link = card.querySelector('a[data-testid="title-link"]');
  return {
    title: t('title'),
    url: link ? link.href : null,
    address: t('address-link'),
    distance: t('distance'),
    review: t('review-score'),
    prices: prices,
    nights_info: t('price-for-x-nights'),
    unit: t('property-card-unit-configuration') || t('recommended-units'),
  };
})
"""

# Merkmale geteilter Unterkünfte (Schlafsaal, Zimmer in fremder Wohnung, Gemeinschaftsbad)
_SHARED_WORDS = (
    "dorm", "bed in ", "beds in ", "shared room", "shared bathroom", "shared toilet",
    "shared apartment", "shared flat", "shared house", "room in shared",
)
_DISTANCE_RE = re.compile(r"([\d.,]+)\s*(km|m|miles?|mi|ft|feet)\b", re.I)
_TO_KM = {"km": 1.0, "m": 0.001, "mile": 1.609, "miles": 1.609, "mi": 1.609, "ft": 0.0003048, "feet": 0.0003048}


def parse_distance_km(text: str | None) -> float | None:
    """'0.4 miles from centre' -> 0.64, '850 m from centre' -> 0.85"""
    if not text or "centre" not in text.lower() and "center" not in text.lower():
        return None
    m = _DISTANCE_RE.search(text)
    if not m:
        return None
    value = parse_number(m.group(1))
    return round(value * _TO_KM[m.group(2).lower()], 2) if value is not None else None


# Zusätzliche, nach Preis sortierte Abfragen pro Unterkunftstyp. Booking zeigt automatisierten
# Browsern oft nur die erste Ergebnisseite; so kommen trotzdem mehr günstige Treffer zusammen.
# None = alle Typen, 201 = Apartments, 204 = Hotels, 220 = Ferienhäuser.
PROPERTY_TYPE_VARIANTS: list[str | None] = [None, "ht_id=201", "ht_id=204", "ht_id=220"]


def build_url(params: SearchParams, offset: int = 0, extra_filter: str | None = None) -> str:
    query: list[tuple[str, str]] = [
        ("ss", params.city),
        ("checkin", params.checkin.isoformat()),
        ("checkout", params.checkout.isoformat()),
        ("group_adults", str(params.adults)),
        ("group_children", str(params.children)),
        ("no_rooms", "1"),
        ("selected_currency", params.currency),
        ("lang", "en-gb"),
        ("order", "price"),
    ]
    query += [("age", str(age)) for age in params.child_ages]
    filters = []
    if params.min_rating and params.min_rating >= 6:
        # Booking kennt nur die Stufen 6/7/8/9 -> nächsttiefere Stufe, Rest filtern wir selbst.
        filters.append(f"review_score={min(9, int(params.min_rating)) * 10}")
    if extra_filter:
        filters.append(extra_filter)
    if filters:
        query.append(("nflt", ";".join(filters)))
    if offset:
        query.append(("offset", str(offset)))
    return f"{BASE_URL}?{urlencode(query)}"


def _clean_url(url: str | None) -> str:
    """Entfernt Tracking-Parameter, behält aber Daten/Personen, damit der Link direkt passt."""
    if not url:
        return ""
    parts = urlsplit(url)
    keep = {"checkin", "checkout", "group_adults", "group_children", "no_rooms", "age", "selected_currency"}
    pairs = [p for p in parts.query.split("&") if p.split("=", 1)[0] in keep]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "&".join(pairs), ""))


def parse_card(raw: dict, params: SearchParams) -> Listing | None:
    name = (raw.get("title") or "").strip()
    prices = [p for p in (raw.get("prices") or []) if p]
    if not name or not prices:
        return None
    # Bei mehreren Preis-Elementen (pro Nacht + total) ist das letzte der Gesamtpreis.
    total = parse_number(prices[-1])
    if total is None:
        return None
    if len(prices) == 1 and "per night" in (raw.get("nights_info") or "").lower():
        total *= params.nights

    rating = review_count = None
    review = raw.get("review") or ""
    m = re.search(r"Scored\s+(\d{1,2}(?:[.,]\d+)?)", review, re.I)
    if not m:  # Fallback: eine Zeile, die nur aus der Note besteht, z.B. "8.1"
        m = re.search(r"^\s*(\d{1,2}(?:[.,]\d+)?)\s*$", review, re.M)
    if m:
        rating = float(m.group(1).replace(",", "."))
        if rating > 10:  # Sicherheitsnetz für unerwartete Formate
            rating = None
    m = re.search(r"([\d,.]+)\s+reviews?", review, re.I)
    if m:
        review_count = parse_int(m.group(1))

    # Nur Zimmertyp und Betten behalten, nicht "Free cancellation", "We have 1 left" usw.
    unit_lines = [
        x.strip()
        for x in (raw.get("unit") or "").splitlines()
        if x.strip() and not x.strip().lower().startswith("recommended for")
    ]
    unit = " · ".join(unit_lines[:2])
    return Listing(
        platform="Booking",
        name=name,
        url=_clean_url(raw.get("url")),
        total_price=total,
        currency=params.currency,
        nights=params.nights,
        rating=rating,
        rating_original=f"{rating:.1f}/10" if rating is not None else None,
        review_count=review_count,
        kind=None,
        location=", ".join(x.strip() for x in (raw.get("address"), raw.get("distance")) if x),
        details=unit or None,
        distance_km=parse_distance_km(raw.get("distance")),
    )


def is_shared(listing: Listing) -> bool:
    text = f"{listing.details or ''} {listing.name}".lower()
    return any(w in text for w in _SHARED_WORDS)


def merge(by_url: dict[str, Listing], listings: list[Listing]) -> int:
    """Fügt Treffer hinzu (pro Unterkunft und Zimmertyp das günstigste) und gibt die Anzahl neuer zurück."""
    new = 0
    for l in listings:
        key = f"{l.url.split('?', 1)[0] or l.name}|{l.details}"
        if key not in by_url:
            new += 1
            by_url[key] = l
        elif l.total_price < by_url[key].total_price:
            by_url[key] = l
    return new


async def search(browser: Browser, params: SearchParams) -> list[Listing]:
    ctx = await new_context(browser)
    page = await ctx.new_page()
    by_url: dict[str, Listing] = {}
    budget = max(1, params.max_pages) * 2  # maximale Anzahl Seitenaufrufe
    loads = 0
    pagination_works = True
    try:
        for variant in PROPERTY_TYPE_VARIANTS:
            offset = 0
            while loads < budget:
                url = build_url(params, offset=offset, extra_filter=variant)
                log.info("Booking Abfrage %d: %s", loads + 1, url)
                loads += 1
                await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                try:
                    await page.wait_for_selector(
                        '[data-testid="property-card"]', timeout=20_000 if loads == 1 else 10_000
                    )
                except Exception:
                    if loads == 1:
                        raise RuntimeError(
                            "Booking hat keine Ergebnisse geliefert (evtl. Captcha/Bot-Schutz oder Stadt "
                            "nicht gefunden). Tipp: mit --sichtbar erneut versuchen."
                        )
                    break  # dieser Unterkunftstyp hat keine Treffer
                raw_cards = await page.evaluate(_EXTRACT_JS)
                parsed = [l for l in (parse_card(r, params) for r in raw_cards) if l]
                new = merge(by_url, parsed)
                await asyncio.sleep(1.5)  # höflich bleiben
                if offset and not new:
                    # Booking ignoriert 'offset' (häufig bei automatisierten Browsern): nur noch erste Seiten laden.
                    pagination_works = False
                # Ergebnisse sind nach Preis sortiert: liegt die Seite schon über dem Maximum, aufhören.
                too_expensive = params.max_price_per_night and parsed and all(
                    l.price_per_night > params.max_price_per_night for l in parsed
                )
                if not pagination_works or too_expensive or not raw_cards:
                    break
                offset += len(raw_cards)  # Booking zeigt je nach Version 15-25 Karten pro Seite
            if loads >= budget:
                break
    finally:
        await ctx.close()
    return list(by_url.values())
