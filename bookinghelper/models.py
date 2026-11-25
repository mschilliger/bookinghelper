"""Gemeinsame Datentypen für Suchparameter und Ergebnisse."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date


@dataclass
class SearchParams:
    city: str
    checkin: date
    checkout: date
    adults: int = 2
    children: int = 0
    child_ages: list[int] = field(default_factory=list)
    # Mindestbewertung auf der 10er-Skala (Booking-Skala). Airbnb (5er-Skala) wird umgerechnet.
    min_rating: float | None = None
    min_reviews: int = 0
    max_price_per_night: float | None = None
    currency: str = "EUR"
    max_distance_km: float | None = None
    # False = nur private Unterkünfte: keine Schlafsäle, kein Zimmer in fremder Wohnung, kein geteiltes Bad.
    include_shared: bool = False
    platforms: tuple[str, ...] = ("booking", "airbnb")
    max_pages: int = 4

    def __post_init__(self) -> None:
        if self.checkout <= self.checkin:
            raise ValueError("Das Abreisedatum muss nach dem Anreisedatum liegen.")
        if self.adults < 1:
            raise ValueError("Mindestens eine erwachsene Person ist nötig.")
        self.currency = self.currency.upper()
        # Fehlende Kinderalter mit 10 Jahren auffüllen (Booking verlangt ein Alter pro Kind).
        ages = list(self.child_ages)[: self.children]
        self.child_ages = ages + [10] * (self.children - len(ages))

    @property
    def nights(self) -> int:
        return (self.checkout - self.checkin).days


@dataclass
class Listing:
    platform: str
    name: str
    url: str
    total_price: float
    currency: str
    nights: int
    rating: float | None  # normalisiert auf 0-10
    rating_original: str | None  # wie auf der Plattform angezeigt, z.B. "4.94/5"
    review_count: int | None = None
    kind: str | None = None  # z.B. "Apartment in Lisbon", "Hotel"
    location: str | None = None
    details: str | None = None
    distance_km: float | None = None  # Entfernung zum Stadtzentrum (Airbnb: geschätzt)
    latitude: float | None = None
    longitude: float | None = None

    @property
    def price_per_night(self) -> float:
        return self.total_price / self.nights if self.nights else self.total_price

    def to_dict(self) -> dict:
        d = asdict(self)
        d["price_per_night"] = round(self.price_per_night, 2)
        return d
