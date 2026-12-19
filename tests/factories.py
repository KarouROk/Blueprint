"""Small builders for test documents."""

from __future__ import annotations

from typing import Any


def minimal_document(**overrides: Any) -> dict[str, Any]:
    """A tiny valid specification that tests can bend into broken shapes."""
    document: dict[str, Any] = {
        "id": "light_switch",
        "name": "Light switch",
        "initial_state": "off",
        "states": [{"id": "off"}, {"id": "on"}, {"id": "broken", "terminal": True}],
        "events": [{"id": "toggle"}, {"id": "smash"}],
        "transitions": [
            {"id": "turn_on", "source": "off", "target": "on", "event": "toggle"},
            {"id": "turn_off", "source": "on", "target": "off", "event": "toggle"},
            {"id": "break_it", "source": "on", "target": "broken", "event": "smash"},
        ],
    }
    document.update(overrides)
    return document
