"""Tabellen-Ausgabe und Export (CSV/JSON)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from rich.console import Console
from rich.table import Table

from .models import Listing, SearchParams
from .search import SearchOutcome

console = Console()


def _money(value: float, currency: str) -> str:
    return f"{currency} {value:,.0f}".replace(",", "'")


def print_results(outcome: SearchOutcome, params: SearchParams, limit: int = 20) -> None:
    for platform, error in outcome.errors.items():
        console.print(f"[yellow]⚠ {platform}: {error}[/yellow]")

    found = ", ".join(f"{p}: {n}" for p, n in outcome.found_before_filter.items())
    console.print(
        f"\n[bold]{params.city}[/bold] · {params.checkin:%d.%m.%Y}–{params.checkout:%d.%m.%Y} "
        f"({params.nights} Nächte) · {params.adults} Erw."
        + (f" + {params.children} Kind(er)" if params.children else "")
        + (f" · Bewertung ≥ {params.min_rating:g}/10" if params.min_rating else "")
        + (f" · max. {_money(params.max_price_per_night, params.currency)}/Nacht" if params.max_price_per_night else "")
        + (f" · max. {params.max_distance_km:g} km vom Zentrum" if params.max_distance_km else "")
        + ("" if params.include_shared else " · nur private Unterkünfte")
    )
    console.print(f"[dim]Gefunden vor Filter: {found or '–'} · nach Filter: {len(outcome.listings)}[/dim]")

    if not outcome.listings:
        console.print("[yellow]Keine passenden Unterkünfte gefunden.[/yellow]")
        return

    table = Table(show_lines=False, header_style="bold")
    table.add_column("#", justify="right")
    table.add_column("Plattform")
    table.add_column("Unterkunft", max_width=42)
    table.add_column("Bewertung", justify="right")
    table.add_column("Bew.", justify="right")
    table.add_column("pro Nacht", justify="right")
    table.add_column("Total", justify="right", style="bold green")
    table.add_column("Zentrum", justify="right")
    table.add_column("Details", max_width=40, style="dim")

    shown = outcome.listings[:limit]
    for i, l in enumerate(shown, 1):
        name = f"[link={l.url}]{l.name}[/link]" if l.url else l.name
        table.add_row(
            str(i),
            l.platform,
            name,
            l.rating_original or "–",
            str(l.review_count) if l.review_count is not None else "–",
            _money(l.price_per_night, l.currency),
            _money(l.total_price, l.currency),
            f"{l.distance_km:.1f} km" if l.distance_km is not None else "–",
            " · ".join(x for x in (l.kind, l.location, l.details) if x),
        )
    console.print(table)
    console.print("[dim]Links:[/dim]")
    for i, l in enumerate(shown, 1):
        console.print(f"[dim]{i:>3}.[/dim] {l.url}", soft_wrap=True, highlight=False)


def export(listings: list[Listing], path: Path) -> None:
    rows = [l.to_dict() for l in listings]
    if path.suffix.lower() == ".json":
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["platform"], delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
    console.print(f"[green]Exportiert nach {path}[/green]")
