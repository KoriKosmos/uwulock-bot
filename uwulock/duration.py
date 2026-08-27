"""Parsing "30m" and rendering "29 minutes left".

Discord has no duration type, so the command takes a string. Accepting only a
compact form keeps the failure mode obvious: either it parses or the user is
told exactly what shape to use, rather than the bot guessing at "half an hour"
and locking someone for the wrong length of time.
"""

import re

# 30m, 2h, 1d, and combinations: 1h30m.
_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_PART = re.compile(r"(\d+)\s*([smhd])", re.IGNORECASE)

# A lock is a joke, not a ban. A month-long one is almost certainly a typo
# with an extra digit, and an indefinite lock is what omitting the duration
# already means.
MAX_SECONDS = 7 * 86400
MIN_SECONDS = 10


class BadDuration(ValueError):
    """Raised with a message meant to be shown to the user verbatim."""


def parse(text):
    """Seconds for "1h30m". None for empty input, meaning indefinite."""
    if text is None or not text.strip():
        return None

    raw = text.strip()
    # Reject anything with leftovers rather than parsing the digits we
    # recognise and ignoring the rest: "30 minutes" must not become 30 seconds.
    if _PART.sub("", raw).strip():
        raise BadDuration(
            f"`{raw}` isn't a duration I understand. Try `30m`, `2h`, `1d` "
            "or `1h30m`."
        )

    total = sum(int(amount) * _UNITS[unit.lower()] for amount, unit in _PART.findall(raw))
    if total == 0:
        raise BadDuration("That's no time at all. Leave it out for an indefinite lock.")
    if total < MIN_SECONDS:
        raise BadDuration(f"Too short — {MIN_SECONDS} seconds is the minimum.")
    if total > MAX_SECONDS:
        raise BadDuration("Too long — 7 days is the maximum. Leave it out for indefinite.")
    return total


def humanise(seconds):
    """"1h 30m" for 5400. Rounds down; "less than a minute" near zero."""
    seconds = int(max(0, seconds))
    if seconds < 60:
        return "less than a minute"
    parts = []
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            parts.append(f"{seconds // size}{unit}")
            seconds %= size
    return " ".join(parts)
