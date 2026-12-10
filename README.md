# Bookinghelper

Findet die **günstigsten Hotels und Apartments** in einer Stadt auf **Booking.com** und **Airbnb**,
mit Mindestbewertung, Zeitraum, Personenzahl und Preisgrenze. Du kannst es auf zwei Arten nutzen:

- **`bookinghelper agent`**: Du schreibst in normaler Sprache, was du suchst. Claude versteht die Anfrage,
  rechnet z.B. «über Ostern» in Daten um, startet die Suche und fasst die besten Optionen zusammen.
- **`bookinghelper suche`**: Direkte Suche mit festen Parametern, ohne KI und ohne API-Kosten.

Die Daten werden live mit einem automatisierten Chromium-Browser (Playwright) von den Webseiten gelesen.

> ⚠️ **Hinweis:** Automatisches Auslesen (Scraping) widerspricht den Nutzungsbedingungen von Booking.com und
> Airbnb. Nutze das Tool nur privat und massvoll. Die Seiten können ihr Layout jederzeit ändern;
> dann muss der jeweilige Scraper angepasst werden. Preise vor der Buchung immer auf der Plattform prüfen.

## Installation

Voraussetzung: Python 3.10 oder neuer.

```bash
git clone https://github.com/mschilliger/bookinghelper.git
cd bookinghelper
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
playwright install chromium
```

Für den Agenten brauchst du zusätzlich einen Anthropic-API-Key (https://console.anthropic.com):

```bash
export ANTHROPIC_API_KEY="sk-ant-…"      # Windows PowerShell: $env:ANTHROPIC_API_KEY="sk-ant-…"
```

## Agent (natürliche Sprache)

```bash
bookinghelper agent
```

Danach einfach schreiben, z.B.:

- *Günstiges Apartment in Rom vom 3. bis 7. April, 2 Personen, mindestens 4.7 Sterne*
- *Lissabon über Ostern, 2 Erwachsene und 1 Kind (6), Bewertung ab 8.5, max. 150 CHF pro Nacht*
- *Und jetzt nur Airbnb, dafür höchstens 2 km vom Zentrum* (Folgefragen funktionieren)

Oder direkt mit einer ersten Anfrage starten:

```bash
bookinghelper agent "Barcelona 12.-15.4.2027, mind. 9 von 10, max 150 CHF/Nacht"
```

Optionen: `--waehrung CHF` (Standardwährung), `--modell …` (Standard `claude-opus-5-5`),
`--sichtbar` (Browserfenster anzeigen).

## Direkte Suche

```bash
bookinghelper suche Lisbon --von 10.03.2027 --bis 14.03.2027 --min-bewertung 8.5 --max-preis 120 --waehrung CHF
```

| Option | Bedeutung |
|---|---|
| `--von`, `--bis` | An- und Abreise (`2027-03-10` oder `10.03.2027`) |
| `--erwachsene`, `--kinder`, `--kinderalter` | Personen (Standard 2 Erwachsene) |
| `--min-bewertung` | z.B. `8.5` (Skala bis 10) oder `4.7` (Werte ≤ 5 gelten als Sterne von 5) |
| `--min-anzahl-bewertungen` | blendet Unterkünfte mit sehr wenigen Bewertungen aus |
| `--max-preis` | maximaler Preis **pro Nacht** |
| `--max-km` | maximale Entfernung zum Stadtzentrum |
| `--waehrung` | z.B. `EUR`, `CHF` (Standard: `EUR` oder Umgebungsvariable `BOOKINGHELPER_WAEHRUNG`) |
| `--plattformen` | `booking`, `airbnb` oder beide |
| `--mit-geteilten` | auch Schlafsäle, Zimmer in fremden Wohnungen und Zimmer mit Gemeinschaftsbad |
| `--seiten` | wie viele Ergebnisseiten pro Plattform geladen werden (Standard 4) |
| `--anzahl` | wie viele Treffer angezeigt werden (Standard 20) |
| `--export datei.csv` / `.json` | Ergebnisse speichern (CSV mit `;` für Excel) |
| `--sichtbar` | Browserfenster anzeigen, z.B. um ein Captcha zu lösen |
| `-v` | aufgerufene URLs anzeigen |

## So funktioniert es

- **Booking.com**: Die Suche wird nach Preis sortiert (`order=price`) und auf die passende Bewertungsstufe
  vorgefiltert. Weil Booking automatisierten Browsern oft nur die erste Ergebnisseite zeigt, werden zusätzlich
  nach Preis sortierte Suchen pro Unterkunftstyp (Apartments, Hotels, Ferienhäuser) abgefragt.
- **Airbnb**: Die Ergebnisse stehen als JSON im Seitenquelltext. Da Airbnb nicht nach Preis sortiert, werden
  mehrere Seiten geladen; die Preisgrenze wird direkt an Airbnb übergeben.
- **Vergleichbarkeit**: Bewertungen werden auf eine 10er-Skala gebracht (Airbnb-Sterne × 2). Preise sind
  Gesamtpreise für den ganzen Aufenthalt, so wie die Plattform sie anzeigt. Die Entfernung zum Zentrum
  stammt bei Booking von der Seite; bei Airbnb wird sie aus den Koordinaten geschätzt.
- **Standardmässig nur private Unterkünfte**: ganze Apartments und Hotelzimmer, keine Schlafsäle oder
  geteilten Bäder (`--mit-geteilten` schaltet das ab).
- **Agent**: Claude (`claude-opus-5-5`) erhält ein Werkzeug `search_accommodations` und ruft es mit den
  aus deiner Anfrage abgeleiteten Parametern auf. Die Ergebnistabelle wird lokal angezeigt; Claude fasst
  zusammen und empfiehlt. Lehnt das Modell eine Anfrage ab, weicht die API automatisch auf ein Ersatzmodell
  aus (`fallbacks="default"`).

## Fehlerbehebung

- **«keine Ergebnisse / Bot-Schutz»**: mit `--sichtbar` erneut versuchen und ggf. das Captcha im Fenster lösen.
  Etwas Pause zwischen vielen Suchen hilft ebenfalls.
- **Stadt nicht gefunden**: den englischen Namen versuchen (`Lisbon` statt `Lissabon`) oder das Land ergänzen
  (`"Valencia, Spain"`).
- **Eigener Chromium/Chrome**: Pfad über `BOOKINGHELPER_CHROMIUM=/pfad/zu/chrome` setzen.

## Entwicklung

```bash
pip install -e ".[dev]"
pytest
```

Projektstruktur:

```
bookinghelper/
  cli.py              Kommandozeile (suche / agent)
  agent.py            Claude-Agent mit dem Werkzeug search_accommodations
  search.py           startet die Scraper parallel, filtert, sortiert, entfernt Duplikate
  scrapers/booking.py Booking.com
  scrapers/airbnb.py  Airbnb
  models.py           Suchparameter und Ergebnis-Datentyp
  output.py           Tabelle und CSV/JSON-Export
tests/                Offline-Tests (ohne Netzwerk und ohne API-Key)
```

Weitere Plattformen lassen sich ergänzen: neues Modul in `scrapers/` mit `search(browser, params)` und
`is_shared(listing)` anlegen und in `scrapers/__init__.py` registrieren.

## Weiteres Projekt in diesem Repository: Ausgaben-Tracker

Im Ordner [`ausgaben/`](ausgaben/) liegt eine separate Handy-Web-App zum Erfassen von Ausgaben
(zwei Tipps pro Ausgabe, Monatsübersicht, Budget pro Kategorie). Details in [`ausgaben/README.md`](ausgaben/README.md).
