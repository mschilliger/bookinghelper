"""Hilfsfunktionen zum Auslesen von Preisen und Zahlen aus Seitentexten."""

from __future__ import annotations

import re

_NUMBER = re.compile(r"\d[\d,.'’   ]*")


def parse_number(text: str | None) -> float | None:
    """Liest die erste Zahl aus einem Text, z.B. '€ 1,234' -> 1234.0, 'CHF 89.50' -> 89.5.

    Die Seiten werden auf Englisch geladen, daher ist ',' Tausender- und '.' Dezimaltrenner.
    Ein einzelnes Komma mit genau zwei Nachkommastellen wird als Dezimaltrenner gelesen.
    """
    if not text:
        return None
    m = _NUMBER.search(text)
    if not m:
        return None
    raw = re.sub(r"[\s'’  ]", "", m.group(0)).rstrip(".,")
    if "," in raw and "." not in raw and re.fullmatch(r"\d+,\d{2}", raw):
        raw = raw.replace(",", ".")
    else:
        raw = raw.replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return None


def parse_int(text: str | None) -> int | None:
    value = parse_number(text)
    return int(value) if value is not None else None
