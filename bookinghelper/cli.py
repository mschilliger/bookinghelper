"""Kommandozeile: `bookinghelper suche …` (direkt) und `bookinghelper agent …` (mit Claude)."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date, datetime
from pathlib import Path

from .output import console, export, print_results


def parse_date(value: str) -> date:
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"Ungültiges Datum '{value}' (erwartet z.B. 2027-03-10 oder 10.03.2027)")


def normalize_rating(value: float | None) -> float | None:
    """Werte bis 5 werden als Sterne (5er-Skala) interpretiert und auf 10 umgerechnet."""
    if value is None:
        return None
    if value <= 5:
        converted = value * 2
        console.print(f"[dim]Mindestbewertung {value:g} als Sterne (von 5) interpretiert = {converted:g}/10.[/dim]")
        return converted
    return value


def build_parser() -> argparse.ArgumentParser:
    default_currency = os.environ.get("BOOKINGHELPER_WAEHRUNG", "EUR")
    parser = argparse.ArgumentParser(
        prog="bookinghelper",
        description="Findet die günstigsten gut bewerteten Hotels und Apartments auf Booking.com und Airbnb.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Aufgerufene URLs anzeigen")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("suche", help="Direkte Suche mit festen Parametern (ohne KI)")
    s.add_argument("stadt", help="Stadt, z.B. Lisbon, Rom, Barcelona")
    s.add_argument("--von", required=True, type=parse_date, help="Anreise (2027-03-10 oder 10.03.2027)")
    s.add_argument("--bis", required=True, type=parse_date, help="Abreise")
    s.add_argument("--erwachsene", type=int, default=2)
    s.add_argument("--kinder", type=int, default=0)
    s.add_argument("--kinderalter", type=int, nargs="*", default=[], help="Alter der Kinder, z.B. --kinderalter 4 9")
    s.add_argument("--min-bewertung", type=float, help="z.B. 8.5 (von 10) oder 4.7 (Sterne von 5)")
    s.add_argument("--min-anzahl-bewertungen", type=int, default=0, help="Mindestanzahl Bewertungen")
    s.add_argument("--max-preis", type=float, help="Maximaler Preis pro Nacht")
    s.add_argument("--waehrung", default=default_currency, help=f"Währung (Standard {default_currency})")
    s.add_argument("--plattformen", nargs="+", default=["booking", "airbnb"], choices=["booking", "airbnb"])
    s.add_argument("--max-km", type=float, help="Maximale Entfernung zum Stadtzentrum in km")
    s.add_argument(
        "--mit-geteilten",
        action="store_true",
        help="Auch Schlafsäle, Zimmer in fremden Wohnungen und Zimmer mit Gemeinschaftsbad anzeigen",
    )
    s.add_argument("--seiten", type=int, default=4, help="Ergebnisseiten pro Plattform (Standard 4)")
    s.add_argument("--anzahl", type=int, default=20, help="Anzahl angezeigter Treffer")
    s.add_argument("--export", type=Path, help="Ergebnisse als .csv oder .json speichern")
    s.add_argument("--sichtbar", action="store_true", help="Browserfenster anzeigen (hilft bei Captchas)")

    a = sub.add_parser("agent", help="Suche in natürlicher Sprache mit Claude")
    a.add_argument("anfrage", nargs="*", help="Optional: erste Anfrage direkt mitgeben")
    a.add_argument("--modell", default="claude-opus-5-5")
    a.add_argument("--waehrung", default=default_currency, help=f"Standard-Währung (Standard {default_currency})")
    a.add_argument("--sichtbar", action="store_true", help="Browserfenster anzeigen (hilft bei Captchas)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    if args.command == "agent":
        from .agent import BookingAgent  # import erst hier: anthropic wird nur für den Agenten gebraucht

        agent = BookingAgent(model=args.modell, default_currency=args.waehrung.upper(), headless=not args.sichtbar)
        agent.chat(" ".join(args.anfrage) or None)
        return 0

    from .models import SearchParams
    from .search import search

    try:
        params = SearchParams(
            city=args.stadt,
            checkin=args.von,
            checkout=args.bis,
            adults=args.erwachsene,
            children=args.kinder,
            child_ages=args.kinderalter,
            min_rating=normalize_rating(args.min_bewertung),
            min_reviews=args.min_anzahl_bewertungen,
            max_price_per_night=args.max_preis,
            currency=args.waehrung,
            max_distance_km=args.max_km,
            include_shared=args.mit_geteilten,
            platforms=tuple(args.plattformen),
            max_pages=args.seiten,
        )
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        return 2

    with console.status(f"Suche Unterkünfte in {params.city} …"):
        outcome = search(params, headless=not args.sichtbar)
    print_results(outcome, params, limit=args.anzahl)
    if args.export:
        export(outcome.listings, args.export)
    return 1 if outcome.errors and not outcome.listings else 0


if __name__ == "__main__":
    sys.exit(main())
