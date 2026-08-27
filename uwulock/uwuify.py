"""Turn ordinary text into uwu-speak.

The transform itself is trivial string munging. The part worth care is what it
must *not* touch: a URL with an "l" in it stops resolving, a mangled `<@1234>`
stops being a mention, and a custom emoji is really `<:name:id>` — rewrite any
of them and the repost is visibly broken rather than funny.

So the text is first split into "protected" spans (left verbatim) and
everything else (uwuified), rather than running the substitutions over the
whole string and hoping.
"""

import random
import re

# Spans that pass through untouched. Order matters inside the alternation:
# fenced blocks must win over inline code, or ``` gets eaten as two inline
# spans and the fence markers survive into the output.
PROTECTED = re.compile(
    r"""
      ```.*?```                 # fenced code block
    | `[^`\n]+`                 # inline code
    | <a?:\w+:\d+>              # custom emoji (animated or not)
    | <(?:@[!&]?|\#)\d+>        # user, role and channel mentions
    | <t:\d+(?::[tTdDfFR])?>    # timestamps
    | https?://\S+              # bare links
    | <https?://\S+>            # links in no-embed brackets
    | :[a-z0-9_+-]+:            # :shortcode: emoji
    """,
    re.DOTALL | re.VERBOSE | re.IGNORECASE,
)

# Whole-word swaps, applied before the letter rules so that "the" reaches "da"
# instead of being turned into "de" by the r/l pass. Matched case-insensitively
# and re-cased to match the original word, so "That" does not come back "dat"
# at the start of a sentence.
WORD_SWAPS = {
    "the": "da",
    "this": "dis",
    "that": "dat",
    "have": "haz",
    "you": "u",
}
WORD_SWAP_RE = re.compile(r"\b(" + "|".join(WORD_SWAPS) + r")\b", re.IGNORECASE)

# Applied in order to each unprotected span, after the word swaps.
SUBSTITUTIONS = [
    # n followed by a vowel becomes ny: "no" -> "nyo", "anime" -> "anyime".
    (re.compile(r"n([aeiou])"), r"ny\1"),
    (re.compile(r"N([aeiou])"), r"Ny\1"),
    (re.compile(r"[rl]"), "w"),
    (re.compile(r"[RL]"), "W"),
    (re.compile(r"ove"), "uv"),
]


def _match_case(source, replacement):
    """Re-case `replacement` to follow `source`: THE -> DA, The -> Da."""
    if source.isupper() and len(source) > 1:
        return replacement.upper()
    if source[:1].isupper():
        return replacement.capitalize()
    return replacement


# Appended to a sentence at random. Kept small on purpose — a long tail of
# rare faces reads as noise rather than a bit.
FACES = [" uwu", " owo", " >w<", " ^-^", " :3", " ~"]

# Japanese-style faces. Separate from FACES because they are much wider on
# screen, so they want to land less often than the two-character ones.
KAOMOJI = [
    " (◕‿◕)",
    " (･ω･)",
    " ( ˘ω˘ )",
    " (＾• ω •＾)",
    " (*≧ω≦*)",
    " ヽ(･∀･)ﾉ",
    " (｡•́‿•̀｡)",
    " (>ω<)",
]

# How often a sentence gets a face at all. Two in three get none, which is
# what the three blank entries in the old nine-item FACES list worked out to.
# Split out so that adding faces changes the variety, not the frequency.
FACE_CHANCE = 1 / 3

# Of the sentences that do get a face, how many get a kaomoji instead of an
# ASCII one.
KAOMOJI_CHANCE = 0.35

# How often a word that can stutter does. Every word stuttering is unreadable;
# none at all loses half the effect.
STUTTER_CHANCE = 0.12

# Words shorter than this never stutter — "a-a-a" is just noise.
STUTTER_MIN_LENGTH = 3


def _stutter(word, rng):
    """Maybe turn "hello" into "h-hello". Leaves non-letter starts alone."""
    if len(word) < STUTTER_MIN_LENGTH or not word[0].isalpha():
        return word
    if rng.random() >= STUTTER_CHANCE:
        return word
    return f"{word[0]}-{word}"


def _pick_face(rng):
    """Maybe return a face to append to a sentence. Usually returns nothing."""
    if rng.random() >= FACE_CHANCE:
        return ""
    pool = KAOMOJI if rng.random() < KAOMOJI_CHANCE else FACES
    return rng.choice(pool)


def _uwuify_span(text, rng):
    """Apply every transform to one unprotected span."""
    text = WORD_SWAP_RE.sub(
        lambda m: _match_case(m.group(0), WORD_SWAPS[m.group(0).lower()]), text
    )
    for pattern, replacement in SUBSTITUTIONS:
        text = pattern.sub(replacement, text)

    # Split on whitespace but keep it, so the original spacing (including
    # newlines) survives the rejoin.
    parts = re.split(r"(\s+)", text)
    parts = [p if p.isspace() or not p else _stutter(p, rng) for p in parts]
    text = "".join(parts)

    # A face after sentence-ending punctuation, not after every full stop in
    # e.g. "3.5", hence the lookahead for a space or end of string.
    return re.sub(
        r"([.!?])(?=\s|$)",
        lambda m: m.group(1) + _pick_face(rng),
        text,
    )


def uwuify(text, seed=None):
    """Return `text` in uwu-speak, leaving links, mentions and code intact.

    `seed` makes the random flourishes reproducible, which is what the tests
    use; leave it None in production so repeated messages differ.
    """
    if not text:
        return text

    rng = random.Random(seed)
    out = []
    cursor = 0
    for match in PROTECTED.finditer(text):
        out.append(_uwuify_span(text[cursor:match.start()], rng))
        out.append(match.group(0))
        cursor = match.end()
    out.append(_uwuify_span(text[cursor:], rng))
    return "".join(out)
