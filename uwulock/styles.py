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
from .uwuify import match_case, uwuify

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


# --- character voices -------------------------------------------------------
#
# These four are word-level rather than letter-level: they rewrite vocabulary
# and cadence instead of mangling spelling, so a message stays readable and
# the joke is in *how* it is said. Each one keeps a small swap table and a
# handful of tags appended to sentences, because a catchphrase on every
# sentence stops being a catchphrase.


def _swap_table(pairs):
    """Compile a whole-word swap table into (regex, mapping).

    Longest first, so "you're" is matched before "you" and does not come back
    as "ya're".
    """
    mapping = {key.lower(): value for key, value in pairs.items()}
    words = sorted(mapping, key=len, reverse=True)
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(word) for word in words) + r")\b",
        re.IGNORECASE,
    )
    return pattern, mapping


def _apply_swaps(text, table):
    pattern, mapping = table
    return pattern.sub(lambda m: match_case(m.group(0), mapping[m.group(0).lower()]), text)


# Sentence-ending punctuation with nothing but space after it, so "3.5" and
# "e.g." are left alone.
_SENTENCE_END = re.compile(r"([.!?])(?=\s|$)")


def _tag_sentences(text, rng, tags, chance, first=None):
    """Append one of `tags` after some sentences.

    `first` forces a specific tag onto the first sentence, for a line that is
    earned rather than rolled for. Tags only ever go *after* punctuation that
    is already there, never onto the end of the span: a span ends where a link
    begins, and text appended there welds onto the URL.
    """
    state = {"first": first}

    def tag(match):
        if state["first"] is not None:
            forced, state["first"] = state["first"], None
            return match.group(1) + forced
        return match.group(1) + (rng.choice(tags) if rng.random() < chance else "")

    return _SENTENCE_END.sub(tag, text)


# --- hulk -------------------------------------------------------------------

# Hulk-speak is a grammar, not an accent: no articles, no copula, and the
# speaker refers to himself by name.
_HULK_SELF = _swap_table({
    "i": "HULK", "me": "HULK", "myself": "HULK",
    "my": "HULK'S", "mine": "HULK'S",
    "i'm": "HULK", "i've": "HULK HAVE", "i'll": "HULK WILL",
})
_HULK_DROP = re.compile(
    r"\b(?:a|an|the|am|is|are|was|were|be|been|being|of)\b", re.IGNORECASE
)
# Dropping words leaves gaps. Collapse runs of two or more only, so a single
# space at a span edge — the one that separates text from a following link —
# still survives.
_GAPS = re.compile(r"[ \t]{2,}")

HULK_TAGS = [" HULK SMASH!", " HULK ANGRY!", " RAAAGH!", " HULK STRONGEST THERE IS!"]


def _hulk_span(text, rng):
    text = _apply_swaps(text, _HULK_SELF)
    text = _HULK_DROP.sub("", text)
    text = _GAPS.sub(" ", text)
    return _tag_sentences(text.upper(), rng, HULK_TAGS, 0.5)


# --- batman -----------------------------------------------------------------

# The growl: everything shouted, every full stop a dramatic pause.
_FULL_STOP = re.compile(r"\.(?=\s|$)")

BATMAN_TAGS = [
    " I'M BATMAN.",
    " THE NIGHT IS MINE.",
    " WHERE ARE THEY?",
    " I WORK ALONE.",
    " GOTHAM NEEDS ME.",
]


def _batman_span(text, rng):
    text = _FULL_STOP.sub("...", text.upper())
    return _tag_sentences(text, rng, BATMAN_TAGS, 0.3)


# --- captain america --------------------------------------------------------

# Earnest, and from 1943. The profanity softening is the load-bearing part;
# the slang is garnish.
_CAP_CLEAN = _swap_table({
    "damn": "darn", "damned": "darned", "hell": "heck", "shit": "shoot",
    "crap": "crud", "bastard": "buster", "goddamn": "gosh darn",
})
_CAP_SLANG = _swap_table({
    "cool": "swell", "awesome": "swell", "great": "terrific",
    "friend": "pal", "guy": "fella", "man": "fella", "yes": "yes sir",
    "amazing": "a real humdinger", "weird": "peculiar",
})

CAP_TAGS = [
    " I can do this all day.",
    " For freedom.",
    " That's the right thing to do.",
]


def _cap_span(text, rng):
    cleaned = _apply_swaps(text, _CAP_CLEAN)
    # Earned, not rolled for: he only says it if there was something to say it
    # about, and only once however much was sworn.
    swore = cleaned != text
    text = _apply_swaps(cleaned, _CAP_SLANG)
    return _tag_sentences(
        text, rng, CAP_TAGS, 0.3, first=" Language!" if swore else None
    )


# --- wolverine --------------------------------------------------------------

_LOGAN_SWAPS = _swap_table({
    "you": "ya", "your": "yer", "you're": "yer", "yours": "yers",
    "yes": "yeah", "yeah": "yeah", "going to": "gonna", "about": "'bout",
    "friend": "bub", "okay": "awright", "old": "ol'",
})
# -ing at the end of a word, but not "sing", "ring", "thing" — anything where
# the stem would be too short to survive losing the g.
_DROPPED_G = re.compile(r"\b(\w{3,}?)ing\b", re.IGNORECASE)

LOGAN_TAGS = [" Bub.", " *snikt*", " Don't make me say it twice.", " Hmph."]


def _logan_span(text, rng):
    text = _apply_swaps(text, _LOGAN_SWAPS)
    text = _DROPPED_G.sub(lambda m: m.group(1) + "in'", text)
    return _tag_sentences(text, rng, LOGAN_TAGS, 0.3)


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
        Style("hulk", "Hulk", "HULK SMASH! No articles, no copula.",
              _spanwise(_hulk_span)),
        Style("batman", "Batman", "THE GROWL. Everything is dramatic.",
              _spanwise(_batman_span)),
        Style("cap", "Captain America", "Earnest, and from 1943. Language!",
              _spanwise(_cap_span)),
        Style("logan", "Wolverine", "Gruff, droppin' his g's, bub.",
              _spanwise(_logan_span)),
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
