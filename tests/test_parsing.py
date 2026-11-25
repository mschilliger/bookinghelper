"""Offline-Tests für das Auslesen der Rohdaten (ohne Browser und Netzwerk)."""

import base64
import json
from datetime import date

import pytest

from bookinghelper.models import Listing, SearchParams
from bookinghelper.parsing import parse_number
from bookinghelper.scrapers import airbnb, booking
from bookinghelper.search import apply_filters


@pytest.fixture
def params():
    return SearchParams(city="Lisbon", checkin=date(2027, 3, 10), checkout=date(2027, 3, 14), currency="EUR")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("€ 76", 76.0),
        ("CHF 1,234", 1234.0),
        ("Fr. 421 for 3 nights", 421.0),
        ("€ 89.50", 89.5),
        ("€ 89,50", 89.5),
        ("US$2,050", 2050.0),
        ("", None),
        ("no price", None),
    ],
)
def test_parse_number(text, expected):
    assert parse_number(text) == expected


def test_booking_card(params):
    raw = {
        "title": "Zuni Guest House",
        "url": "https://www.booking.com/hotel/pt/zuni.en-gb.html?aid=1&label=x&checkin=2027-03-10&checkout=2027-03-14&group_adults=2&srpvid=abc",
        "address": "Penha de Franca, Lisbon",
        "distance": "1.4 miles from centre",
        "review": "Scored 8.5\n8.5\nVery good\n1,285 reviews",
        "prices": ["€ 31", "€ 125"],
        "nights_info": "4 nights, 2 adults",
        "unit": "Double Room\n1 double bed\nFree cancellation\nWe have 1 left at this price",
    }
    l = booking.parse_card(raw, params)
    assert l.total_price == 125
    assert l.price_per_night == 31.25
    assert l.rating == 8.5
    assert l.review_count == 1285
    assert l.details == "Double Room · 1 double bed"
    assert l.distance_km == pytest.approx(2.25, abs=0.01)
    assert "aid=" not in l.url and "srpvid" not in l.url
    assert "checkin=2027-03-10" in l.url
    assert not booking.is_shared(l)


def test_booking_card_without_score_and_shared(params):
    raw = {
        "title": "Urban Hostel",
        "url": "https://www.booking.com/hotel/pt/urban.html",
        "review": "New to Booking.com",
        "prices": ["€ 76"],
        "unit": "2 beds in dormitories",
    }
    l = booking.parse_card(raw, params)
    assert l.rating is None
    assert booking.is_shared(l)


def test_booking_url_filters(params):
    params.min_rating = 8.5
    url = booking.build_url(params, extra_filter="ht_id=201")
    assert "order=price" in url
    assert "nflt=review_score%3D80%3Bht_id%3D201" in url


def _airbnb_result(price_line, rating="4.92 (565)", title="Apartment in Lisbon", listing_id="20686195"):
    return {
        "avgRatingLocalized": rating,
        "avgRatingA11yLabel": "4.92 out of 5 average rating,  565 reviews",
        "structuredDisplayPrice": {"primaryLine": price_line},
        "title": title,
        "eyebrowLocation": "Lisbon",
        "nameLocalized": {"localizedStringWithTranslationPreference": "Lisbon Love Apartments"},
        "demandStayListing": {
            "id": base64.b64encode(f"DemandStayListing:{listing_id}".encode()).decode(),
            "location": {"coordinate": {"latitude": 38.71, "longitude": -9.14}},
        },
        "structuredContent": {"primaryLine": [{"body": "1 bedroom"}, {"body": "2 beds"}]},
    }


def test_airbnb_qualified_price(params):
    r = _airbnb_result({"price": "€627", "qualifier": "for 4 nights"})
    l = airbnb.parse_result(r, params)
    assert l.total_price == 627
    assert l.rating == pytest.approx(9.84)
    assert l.rating_original == "4.92/5"
    assert l.review_count == 565
    assert l.url.startswith("https://www.airbnb.com/rooms/20686195?")
    assert l.details == "1 bedroom, 2 beds"


def test_airbnb_ordered_price(params):
    r = _airbnb_result(
        {
            "accessibilityLabel": "Fr. 421 for 4 nights",
            "orderedComponents": [
                {"discountedPrice": "Fr. 421"},
                {"qualifier": "for 4 nights"},
            ],
        }
    )
    assert airbnb.parse_result(r, params).total_price == 421


def test_airbnb_per_night_price(params):
    r = _airbnb_result({"price": "€100", "qualifier": "night"})
    assert airbnb.parse_result(r, params).total_price == 400


def test_airbnb_new_listing_has_no_rating(params):
    r = _airbnb_result({"price": "€300", "qualifier": "for 4 nights"}, rating="New")
    assert airbnb.parse_result(r, params).rating is None


def test_airbnb_extract_results():
    payload = {
        "niobeClientData": [
            ["key", {"data": {"presentation": {"staysSearch": {"results": {
                "searchResults": [{"a": 1}],
                "paginationInfo": {"pageCursors": ["c1", "c2"]},
            }}}}}]
        ]
    }
    html = f'<script id="data-deferred-state-0" type="application/json">{json.dumps(payload)}</script>'
    results, cursors = airbnb.extract_results(html)
    assert results == [{"a": 1}]
    assert cursors == ["c1", "c2"]


def test_airbnb_shared_detection():
    def mk(kind, name="x"):
        return Listing("Airbnb", name, "u", 100, "EUR", 2, 9.5, None, kind=kind)

    assert airbnb.is_shared(mk("Room in Barcelona"))
    assert airbnb.is_shared(mk("Shared room in Lisbon"))
    assert not airbnb.is_shared(mk("Apartment in Lisbon"))
    assert not airbnb.is_shared(mk("Room in boutique hotel"))


def test_apply_filters_and_sort(params):
    params.min_rating = 9.0
    params.max_price_per_night = 100
    ls = [
        Listing("Booking", "teuer", "https://b/1", 500, "EUR", 4, 9.5, None),  # 125/Nacht
        Listing("Booking", "schlecht", "https://b/2", 200, "EUR", 4, 8.0, None),
        Listing("Airbnb", "gut", "https://a/3", 300, "EUR", 4, 9.6, None),
        Listing("Booking", "beste", "https://b/4", 250, "EUR", 4, 9.1, None),
        Listing("Booking", "beste", "https://b/4?x=1", 280, "EUR", 4, 9.1, None),  # Duplikat, teurer
        Listing("Airbnb", "ohne", "https://a/5", 100, "EUR", 4, None, None),
    ]
    out = apply_filters(ls, params)
    assert [l.name for l in out] == ["beste", "gut"]


def test_search_params_validation():
    with pytest.raises(ValueError):
        SearchParams(city="X", checkin=date(2027, 1, 5), checkout=date(2027, 1, 5))
    p = SearchParams(city="X", checkin=date(2027, 1, 5), checkout=date(2027, 1, 8), children=2, child_ages=[4])
    assert p.child_ages == [4, 10]
    assert p.nights == 3
