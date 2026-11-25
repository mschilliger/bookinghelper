"""Claude-Agent: versteht Anfragen in natürlicher Sprache und ruft die Unterkunftssuche auf."""

from __future__ import annotations

import json
from datetime import date

import anthropic
from rich.markdown import Markdown

from .models import SearchParams
from .output import console, print_results
from .search import search

DEFAULT_MODEL = "claude-opus-5-5"

SEARCH_TOOL = {
    "name": "search_accommodations",
    "description": (
        "Sucht live auf Booking.com und Airbnb nach Hotels und Apartments in einer Stadt für einen "
        "Zeitraum, filtert nach Mindestbewertung und Preis und gibt die günstigsten Treffer sortiert "
        "nach Gesamtpreis zurück. Eine Suche dauert etwa 10-30 Sekunden. Bewertungen sind auf eine "
        "10er-Skala normalisiert (Airbnb-Sterne x 2). Preise sind Gesamtpreise für den ganzen Aufenthalt "
        "inkl. der von der Plattform angezeigten Gebühren."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "city": {"type": "string", "description": "Stadt, am besten auf Englisch, z.B. 'Lisbon', 'Rome'."},
            "checkin": {"type": "string", "description": "Anreisedatum YYYY-MM-DD."},
            "checkout": {"type": "string", "description": "Abreisedatum YYYY-MM-DD."},
            "adults": {"type": "integer", "minimum": 1, "description": "Anzahl Erwachsene (Standard 2)."},
            "children": {"type": "integer", "minimum": 0, "description": "Anzahl Kinder (Standard 0)."},
            "child_ages": {
                "type": "array",
                "items": {"type": "integer", "minimum": 0, "maximum": 17},
                "description": "Alter der Kinder, falls bekannt.",
            },
            "min_rating": {
                "type": "number",
                "minimum": 0,
                "maximum": 10,
                "description": "Mindestbewertung auf der 10er-Skala. 4.5 Sterne (5er-Skala) = 9.0.",
            },
            "min_reviews": {
                "type": "integer",
                "minimum": 0,
                "description": "Mindestanzahl Bewertungen, um Unterkünfte mit sehr wenigen Bewertungen auszuschliessen.",
            },
            "max_price_per_night": {"type": "number", "description": "Maximaler Preis pro Nacht in der gewählten Währung."},
            "currency": {"type": "string", "description": "Währung, z.B. EUR oder CHF."},
            "platforms": {
                "type": "array",
                "items": {"type": "string", "enum": ["booking", "airbnb"]},
                "description": "Welche Plattformen durchsucht werden (Standard: beide).",
            },
            "max_distance_km": {
                "type": "number",
                "description": "Maximale Entfernung zum Stadtzentrum in km (bei Airbnb geschätzt).",
            },
            "include_shared": {
                "type": "boolean",
                "description": (
                    "Auch geteilte Unterkünfte einschliessen: Schlafsäle, Zimmer in fremden Wohnungen, "
                    "Gemeinschaftsbad (Standard: nein, nur private Hotelzimmer und ganze Apartments)."
                ),
            },
            "max_results": {"type": "integer", "minimum": 1, "maximum": 40, "description": "Anzahl zurückgegebener Treffer (Standard 15)."},
        },
        "required": ["city", "checkin", "checkout"],
        "additionalProperties": False,
    },
}


def _system_prompt(default_currency: str) -> str:
    today = date.today()
    return f"""Du bist ein Reiseassistent, der die günstigsten gut bewerteten Unterkünfte findet.
Heute ist {today:%A, %d.%m.%Y} ({today.isoformat()}).

Arbeitsweise:
- Nutze das Werkzeug search_accommodations für jede Preisfrage; erfinde nie Preise oder Unterkünfte.
- Fehlen Stadt oder Reisedaten, frage kurz nach, bevor du suchst. Relative Angaben wie "über Ostern"
  oder "nächstes Wochenende" rechnest du selbst in konkrete Daten um und nennst sie in der Antwort.
- Ohne Angabe: 2 Erwachsene, Währung {default_currency}, keine Mindestbewertung.
- Sterne-Angaben (z.B. "mindestens 4.5 Sterne") beziehen sich auf die 5er-Skala: mal 2 rechnen.
- Liefert eine Suche zu wenige Treffer, darfst du die Filter einmal sinnvoll lockern und sagst, was du geändert hast.
- Fällt eine Plattform aus (Fehlermeldung im Ergebnis), erwähne das kurz.

Antwort:
- Die vollständige Ergebnistabelle wird dem Nutzer bereits angezeigt. Wiederhole sie nicht,
  sondern fasse auf Deutsch kurz zusammen: die 3-5 besten Optionen (Preis-Leistung), mit Gesamtpreis,
  Preis pro Nacht, Bewertung, Plattform und Link, plus Auffälligkeiten (z.B. geteiltes Bad,
  wenige Bewertungen, Lage weit vom Zentrum).
- Weise darauf hin, dass Preise sich ändern können und vor der Buchung auf der Plattform zu prüfen sind."""


class BookingAgent:
    def __init__(self, model: str = DEFAULT_MODEL, default_currency: str = "EUR", headless: bool = True):
        self.client = anthropic.Anthropic()
        self.model = model
        self.default_currency = default_currency
        self.headless = headless
        self.system = _system_prompt(default_currency)
        self.messages: list[dict] = []

    # --- Werkzeug ---------------------------------------------------------------------------
    def _run_search(self, args: dict) -> str:
        try:
            params = SearchParams(
                city=args["city"],
                checkin=date.fromisoformat(args["checkin"]),
                checkout=date.fromisoformat(args["checkout"]),
                adults=int(args.get("adults") or 2),
                children=int(args.get("children") or 0),
                child_ages=list(args.get("child_ages") or []),
                min_rating=args.get("min_rating"),
                min_reviews=int(args.get("min_reviews") or 0),
                max_price_per_night=args.get("max_price_per_night"),
                currency=args.get("currency") or self.default_currency,
                platforms=tuple(args.get("platforms") or ("booking", "airbnb")),
                max_distance_km=args.get("max_distance_km"),
                include_shared=bool(args.get("include_shared", False)),
            )
        except (KeyError, ValueError, TypeError) as e:
            raise ValueError(f"Ungültige Suchparameter: {e}") from e

        limit = int(args.get("max_results") or 15)
        with console.status(f"Suche Unterkünfte in {params.city} …"):
            outcome = search(params, headless=self.headless)
        print_results(outcome, params, limit=max(limit, 20))

        return json.dumps(
            {
                "search": {
                    "city": params.city,
                    "checkin": params.checkin.isoformat(),
                    "checkout": params.checkout.isoformat(),
                    "nights": params.nights,
                    "currency": params.currency,
                },
                "found_before_filter": outcome.found_before_filter,
                "matching_after_filter": len(outcome.listings),
                "errors": outcome.errors,
                "results": [
                    {
                        "rank": i,
                        "platform": l.platform,
                        "name": l.name,
                        "type": l.kind,
                        "location": l.location,
                        "distance_to_centre_km": l.distance_km,
                        "details": l.details,
                        "rating_10": l.rating,
                        "rating_shown": l.rating_original,
                        "reviews": l.review_count,
                        "total_price": round(l.total_price, 2),
                        "price_per_night": round(l.price_per_night, 2),
                        "url": l.url,
                    }
                    for i, l in enumerate(outcome.listings[:limit], 1)
                ],
            },
            ensure_ascii=False,
        )

    def _execute_tool(self, block) -> dict:
        result = {"type": "tool_result", "tool_use_id": block.id}
        if block.name != SEARCH_TOOL["name"]:
            return {**result, "content": f"Unbekanntes Werkzeug: {block.name}", "is_error": True}
        try:
            return {**result, "content": self._run_search(block.input)}
        except Exception as e:  # Fehler an Claude zurückgeben, damit es reagieren kann
            console.print(f"[red]Suche fehlgeschlagen: {e}[/red]")
            return {**result, "content": f"Fehler bei der Suche: {e}", "is_error": True}

    # --- Agenten-Schleife ---------------------------------------------------------------------
    def ask(self, user_text: str, max_steps: int = 8) -> str:
        self.messages.append({"role": "user", "content": user_text})
        for _ in range(max_steps):
            with console.status("Claude denkt nach …"):
                response = self.client.beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=self.system,
                    tools=[SEARCH_TOOL],
                    messages=self.messages,
                    thinking={"type": "adaptive"},
                    output_config={"effort": "medium"},
                    # Bei einer Ablehnung durch Sicherheitsfilter automatisch auf ein Ersatzmodell ausweichen.
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "refusal":
                return "Die Anfrage wurde vom Modell abgelehnt. Bitte formuliere sie anders."

            tool_calls = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason == "tool_use" and tool_calls:
                # Alle Ergebnisse in einer einzigen user-Nachricht zurückgeben.
                self.messages.append({"role": "user", "content": [self._execute_tool(b) for b in tool_calls]})
                continue

            text = "\n".join(b.text for b in response.content if b.type == "text").strip()
            if response.stop_reason == "max_tokens":
                text += "\n\n_(Antwort wurde wegen Längenlimit abgeschnitten.)_"
            return text or "(keine Antwort)"
        return "Abgebrochen: zu viele Suchschritte in einer Anfrage."

    def chat(self, first_prompt: str | None = None) -> None:
        console.print(
            "[bold]Bookinghelper-Agent[/bold] – beschreibe, was du suchst, z.B. "
            "[italic]«Günstiges Apartment in Rom vom 3. bis 7. April, 2 Personen, mind. 4.7 Sterne»[/italic]. "
            "Beenden mit [bold]exit[/bold] oder Ctrl+C.\n"
        )
        prompt = first_prompt
        while True:
            if prompt is None:
                try:
                    prompt = console.input("[bold cyan]Du:[/bold cyan] ").strip()
                except (EOFError, KeyboardInterrupt):
                    console.print()
                    return
            if prompt.lower() in {"exit", "quit", "q", "ende"}:
                return
            if prompt:
                self._print_answer(prompt)
            prompt = None

    def _print_answer(self, prompt: str) -> None:
        try:
            answer = self.ask(prompt)
        except (anthropic.AuthenticationError, TypeError) as e:
            if isinstance(e, TypeError) and "authentication" not in str(e):
                raise
            console.print("[red]Kein gültiger Anthropic-API-Key. Setze ANTHROPIC_API_KEY (siehe README).[/red]")
            raise SystemExit(1)
        except anthropic.RateLimitError:
            console.print("[yellow]Rate-Limit erreicht – bitte kurz warten und nochmals versuchen.[/yellow]")
            self._drop_unanswered_turn()
            return
        except anthropic.APIStatusError as e:
            console.print(f"[red]API-Fehler {e.status_code}: {e.message}[/red]")
            self._drop_unanswered_turn()
            return
        except anthropic.APIConnectionError:
            console.print("[red]Keine Verbindung zur Anthropic-API.[/red]")
            self._drop_unanswered_turn()
            return
        console.print()
        console.print(Markdown(answer))
        console.print()

    def _drop_unanswered_turn(self) -> None:
        """Nach einem API-Fehler den Verlauf bis zur letzten abgeschlossenen Antwort zurücksetzen."""
        while self.messages and not (
            self.messages[-1]["role"] == "assistant"
            and not any(getattr(b, "type", None) == "tool_use" for b in self.messages[-1]["content"])
        ):
            self.messages.pop()
