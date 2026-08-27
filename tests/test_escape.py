"""Tests for the /uwuescape odds and the /uwulocked rendering helpers."""

import time

from uwulock.bot import (
    ESCAPE_BASE_CHANCE,
    ESCAPE_MAX_CHANCE,
    ESCAPE_PITY,
    _describe_lock,
    _escape_chance,
    _style_label,
)


def test_first_roll_uses_the_base_chance():
    assert _escape_chance(0) == ESCAPE_BASE_CHANCE


def test_odds_improve_with_each_failure():
    assert _escape_chance(1) == ESCAPE_BASE_CHANCE + ESCAPE_PITY
    assert _escape_chance(3) > _escape_chance(2)


def test_odds_are_capped_so_pity_cannot_exceed_certainty():
    assert _escape_chance(1000) == ESCAPE_MAX_CHANCE


def test_a_locked_user_is_never_guaranteed_to_escape():
    """Capped below 1.0 on purpose — the lock should never free itself."""
    assert ESCAPE_MAX_CHANCE < 1.0


def test_describe_an_indefinite_lock_omits_a_deadline():
    line = _describe_lock(42, {"style": "uwu", "until": None})
    assert line == "- <@42> — uwu"


def test_describe_a_timed_lock_shows_what_is_left():
    now = time.time()
    line = _describe_lock(42, {"style": "mock", "until": now + 5400}, now=now)
    assert line == "- <@42> — mock, 1h 30m left"


def test_describe_falls_back_for_an_unknown_style():
    line = _describe_lock(42, {"style": "gone", "until": None})
    assert line == "- <@42> — uwu"


def test_chaos_labels_as_chaos():
    assert _style_label("chaos") == "chaos"
