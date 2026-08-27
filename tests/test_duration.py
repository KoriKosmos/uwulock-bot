"""Tests for duration parsing. The rejections matter more than the accepts."""

import pytest

from uwulock.duration import BadDuration, MAX_SECONDS, humanise, parse


@pytest.mark.parametrize(
    "text,seconds",
    [
        ("30m", 1800),
        ("2h", 7200),
        ("1d", 86400),
        ("1h30m", 5400),
        ("1h 30m", 5400),
        ("60s", 60),
        ("2H", 7200),
    ],
)
def test_accepted_forms(text, seconds):
    assert parse(text) == seconds


@pytest.mark.parametrize("text", [None, "", "   "])
def test_no_duration_means_indefinite(text):
    assert parse(text) is None


def test_trailing_junk_is_rejected_rather_than_half_parsed():
    """"30 minutes" must not quietly become 30 seconds."""
    with pytest.raises(BadDuration):
        parse("30 minutes")


@pytest.mark.parametrize("text", ["soon", "1w", "-5m", "5x"])
def test_nonsense_is_rejected(text):
    with pytest.raises(BadDuration):
        parse(text)


def test_zero_is_rejected():
    with pytest.raises(BadDuration):
        parse("0m")


def test_too_short_is_rejected():
    with pytest.raises(BadDuration):
        parse("1s")


def test_too_long_is_rejected():
    with pytest.raises(BadDuration):
        parse("30d")


def test_the_maximum_itself_is_allowed():
    assert parse("7d") == MAX_SECONDS


@pytest.mark.parametrize(
    "seconds,text",
    [
        (30, "less than a minute"),
        (60, "1m"),
        (5400, "1h 30m"),
        (86400, "1d"),
        (90061, "1d 1h 1m"),
        (-5, "less than a minute"),
    ],
)
def test_humanise(seconds, text):
    assert humanise(seconds) == text
