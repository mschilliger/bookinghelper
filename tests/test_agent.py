"""Tests der Agenten-Schleife mit einem simulierten Claude (kein API-Key nötig)."""

import json
from types import SimpleNamespace

import pytest

from bookinghelper import agent as agent_mod
from bookinghelper.models import Listing
from bookinghelper.search import SearchOutcome


def _text(t):
    return SimpleNamespace(type="text", text=t)


def _tool_use(input_, id_="tu_1"):
    return SimpleNamespace(type="tool_use", id=id_, name="search_accommodations", input=input_)


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        # Kopie der Nachrichtenliste, da der Agent sie später weiter verändert
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)


@pytest.fixture
def make_agent(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    def _make(responses, outcome=None):
        a = agent_mod.BookingAgent()
        fake = FakeMessages(responses)
        a.client = SimpleNamespace(beta=SimpleNamespace(messages=fake))
        searches = []

        def fake_search(params, headless=True):
            searches.append(params)
            return outcome or SearchOutcome(listings=[])

        monkeypatch.setattr(agent_mod, "search", fake_search)
        monkeypatch.setattr(agent_mod, "print_results", lambda *a, **k: None)
        return a, fake, searches

    return _make


def test_tool_call_then_answer(make_agent):
    listing = Listing("Booking", "Casa Pince", "https://b/1", 348, "CHF", 3, 9.0, "9.0/10", 2068, distance_km=0.8)
    responses = [
        SimpleNamespace(
            stop_reason="tool_use",
            content=[_tool_use({"city": "Barcelona", "checkin": "2027-04-12", "checkout": "2027-04-15",
                                "min_rating": 9, "currency": "CHF", "max_results": 5})],
        ),
        SimpleNamespace(stop_reason="end_turn", content=[_text("Casa Pince ist am günstigsten.")]),
    ]
    a, fake, searches = make_agent(responses, SearchOutcome(listings=[listing], found_before_filter={"booking": 10}))

    answer = a.ask("Barcelona 12.-15. April, mind. 9")

    assert answer == "Casa Pince ist am günstigsten."
    assert searches[0].city == "Barcelona" and searches[0].min_rating == 9 and searches[0].nights == 3
    # Zweiter API-Aufruf enthält das Werkzeug-Ergebnis
    tool_result = fake.calls[1]["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and tool_result["tool_use_id"] == "tu_1"
    payload = json.loads(tool_result["content"])
    assert payload["results"][0]["name"] == "Casa Pince"
    assert payload["results"][0]["distance_to_centre_km"] == 0.8
    # Anfrage-Parameter
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default"
    assert "Heute ist" in call["system"]


def test_invalid_tool_input_is_reported_as_error(make_agent):
    responses = [
        SimpleNamespace(stop_reason="tool_use",
                        content=[_tool_use({"city": "Rom", "checkin": "2027-04-07", "checkout": "2027-04-03"})]),
        SimpleNamespace(stop_reason="end_turn", content=[_text("Das Abreisedatum liegt vor der Anreise.")]),
    ]
    a, fake, searches = make_agent(responses)
    a.ask("Rom")
    tool_result = fake.calls[1]["messages"][-1]["content"][0]
    assert tool_result["is_error"] is True
    assert not searches


def test_refusal(make_agent):
    a, _, _ = make_agent([SimpleNamespace(stop_reason="refusal", content=[])])
    assert "abgelehnt" in a.ask("…")


def test_drop_unanswered_turn(make_agent):
    a, _, _ = make_agent([])
    a.messages = [
        {"role": "user", "content": "erste Frage"},
        {"role": "assistant", "content": [_text("Antwort")]},
        {"role": "user", "content": "zweite Frage"},
    ]
    a._drop_unanswered_turn()
    assert len(a.messages) == 2 and a.messages[-1]["role"] == "assistant"
