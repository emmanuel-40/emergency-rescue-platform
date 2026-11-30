"""Onboarding transitions are checked without a database."""

from __future__ import annotations

from app.services.onboarding import (
    ALLOWED_TRANSITIONS,
    ONBOARDED,
    PENDING,
    REJECTED,
    can_transition,
)


def test_pending_can_be_onboarded_or_rejected() -> None:
    assert can_transition(PENDING, ONBOARDED)
    assert can_transition(PENDING, REJECTED)
    assert not can_transition(PENDING, PENDING)


def test_terminal_states_cannot_change() -> None:
    assert ALLOWED_TRANSITIONS[ONBOARDED] == frozenset()
    assert ALLOWED_TRANSITIONS[REJECTED] == frozenset()
    assert not can_transition(ONBOARDED, REJECTED)
    assert not can_transition(REJECTED, ONBOARDED)


def test_unknown_state_cannot_transition() -> None:
    assert not can_transition("unknown", ONBOARDED)
