"""Parsing of UWULOCK_OVERRIDE_IDS."""
from uwulock.bot import parse_override_ids


def test_empty_and_unset_yield_no_overrides():
    assert parse_override_ids(None) == frozenset()
    assert parse_override_ids("") == frozenset()
    assert parse_override_ids("  ") == frozenset()


def test_single_id():
    assert parse_override_ids("293023468432130059") == frozenset({293023468432130059})


def test_several_ids_with_whitespace_and_trailing_comma():
    assert parse_override_ids(" 1, 2 ,3, ") == frozenset({1, 2, 3})


def test_non_numeric_entries_are_dropped_not_fatal():
    """A typo should not take the bot down, nor grant anyone anything."""
    assert parse_override_ids("1,nope,2") == frozenset({1, 2})
