"""The transforms a lock can be set to, and the registry that names them.

Every style is `f(text, seed=None) -> str` and must leave protected markup
alone, which it gets for free by routing through apply_outside_protected.
Adding one means writing the function and adding a Style to STYLES; nothing
in the relay, the store or the commands has to change.

Seeds exist so the tests can pin the random ones. In production the seed is
None and every message rolls fresh.
"""

import random
import re

from .protect import apply_outside_protected
from .uwuify import uwuify

# Latin letters and digits have full-width twins at a fixed offset; space has
# its own codepoint (an ideographic space) rather than following the pattern.
_FULLWIDTH_OFFSET = 0xFF01 - 0x21
_IDEOGRAPHIC_SPACE = "　"

# Not every letter exists as a superscript in Unicode. The gaps are why smol
# text falls back to the original character instead of dropping it.
_SMOL = {
    "a": "ᵃ", "b": "ᵇ", "c": "ᶜ", "d": "ᵈ", "e": "ᵉ", "f": "ᶠ", "g": "ᵍ",
    "h": "ʰ", "i": "ⁱ", "j": "ʲ", "k": "ᵏ", "l": "ˡ", "m": "ᵐ", "n": "ⁿ",
    "o": "ᵒ", "p": "ᵖ", "q": "۹", "r": "ʳ", "s": "ˢ", "t": "ᵗ", "u": "ᵘ",
    "v": "ᵛ", "w": "ʷ", "x": "ˣ", "y": "ʸ", "z": "ᶻ",
    "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
    "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
    "+": "⁺", "-": "⁻", "=": "⁼", "(": "⁽", ")": "⁾",
}

# How often mock case flips out of strict alternation. Perfect alternation
# reads as a machine; the occasional double letter reads as a person typing
# badly on purpose, which is the joke.
MOCK_JITTER = 0.25


def _mock_span(text, rng):
    """sPoNgEbOb CaSe, with enough jitter to look hand-typed."""
    out = []
    upper = False
    for char in text:
        if not char.isalpha():
            out.append(char)
            continue
        if rng.random() < MOCK_JITTER:
            upper = not upper          # skip a beat
        out.append(char.upper() if upper else char.lower())
        upper = not upper
    return "".join(out)


def _vapor_span(text, _rng):
    """ｆｕｌｌ ｗｉｄｔｈ. Only ASCII has twins; everything else passes."""
    out = []
    for char in text:
        if char == " ":
            out.append(_IDEOGRAPHIC_SPACE)
        elif "!" <= char <= "~":
            out.append(chr(ord(char) + _FULLWIDTH_OFFSET))
        else:
            out.append(char)
    return "".join(out)


# A run of spaces *between* two non-spaces. The lookarounds matter: a span
# ends where a link or mention begins, so its trailing space has nothing after
# it to clap against, and splitting on it would delete the space and weld the
# text onto the URL.
_INNER_SPACES = re.compile(r"(?<=\S)[ \t]+(?=\S)")


def _clap_span(text, _rng):
    """👏 between 👏 words 👏.

    Newlines are left alone: turning a paragraph break into a clap welds the
    whole message into one unreadable line.
    """
    return "\n".join(_INNER_SPACES.sub(" 👏 ", line) for line in text.split("\n"))


def _smol_span(text, _rng):
    """ᵗⁱⁿʸ. Characters with no superscript form are left as they are."""
    return "".join(_SMOL.get(char.lower(), char) for char in text)


def _spanwise(span_fn):
    """Wrap a span transform into a style: seeded, protection-aware."""

    def style(text, seed=None):
        if not text:
            return text
        rng = random.Random(seed)
        return apply_outside_protected(text, lambda span: span_fn(span, rng))

    return style


class Style:
    """One named transform, plus how it presents itself in Discord."""

    def __init__(self, name, label, description, transform):
        self.name = name
        self.label = label
        self.description = description
        self.transform = transform

    def apply(self, text, seed=None):
        return self.transform(text, seed=seed)


STYLES = {
    style.name: style
    for style in (
        Style("uwu", "uwu", "Da cwassic. wetters swapped, faces, stuttew.", uwuify),
        Style("mock", "mock", "sPoNgEbOb CaSe.", _spanwise(_mock_span)),
        Style("vapor", "vaporwave", "Ｆｕｌｌ ｗｉｄｔｈ.", _spanwise(_vapor_span)),
        Style("clap", "clap", "👏 Between 👏 every 👏 word.", _spanwise(_clap_span)),
        Style("smol", "smol", "ᵗⁱⁿʸ ˢᵘᵖᵉʳˢᶜʳⁱᵖᵗ ᵗᵉˣᵗ.", _spanwise(_smol_span)),
    )
}

DEFAULT_STYLE = "uwu"

# A lock set to this rolls a different style for every message it sees.
CHAOS = "chaos"


def resolve(name):
    """The Style for `name`, falling back to the default for anything unknown.

    Unknown names reach here from the persisted state after a style has been
    renamed or removed, so this must not raise — a lock whose style no longer
    exists should degrade to uwu, not break every message that user sends.
    """
    if name == CHAOS:
        return STYLES[random.choice(sorted(STYLES))]
    return STYLES.get(name, STYLES[DEFAULT_STYLE])


def apply_style(name, text, seed=None):
    """Transform `text` with the named style."""
    return resolve(name).apply(text, seed=seed)


def choices():
    """(name, label) for every style plus chaos, for the command's options."""
    listed = [(style.name, style.label) for style in STYLES.values()]
    listed.append((CHAOS, "chaos (a different style every message)"))
    return listed
