from . import airbnb, booking

SCRAPERS = {
    "booking": booking,
    "airbnb": airbnb,
}

__all__ = ["SCRAPERS", "airbnb", "booking"]
