"""Tests for the text transform.

The flourishes are random, so anything asserting on exact output pins a seed.
The protection tests do not need one: a protected span must survive whatever
the dice say.
"""

import pytest

from uwulock.uwuify import uwuify


@pytest.mark.parametrize(
    "protected",
    [
        "https://example.com/really/long-url",
        "<https://example.com/no-embed>",
        "<@1234567890>",
        "<@!1234567890>",
        "<@&1234567890>",
        "<#1234567890>",
        "<:pepe:987654321>",
        "<a:spin:987654321>",
        "<t:1700000000:R>",
        ":joy:",
        "`inline code with real letters`",
        "```\nfenced block\nreally long\n```",
    ],
)
def test_protected_spans_survive(protected):
    """Anything Discord parses as markup has to come back byte-identical."""
    for seed in range(20):
        assert protected in uwuify(f"look at {protected} please", seed=seed)


def test_letters_are_rewritten():
    out = uwuify("hello world", seed=0)
    assert "w" in out
    assert "hello world" not in out


def test_word_swaps_keep_their_case():
    assert uwuify("That", seed=0).startswith("Dat")
    assert uwuify("the", seed=0).startswith("da")


def test_empty_input_is_returned_unchanged():
    assert uwuify("") == ""
    assert uwuify(None) is None


def test_is_deterministic_for_a_given_seed():
    text = "Hello there! This is a nice long sentence, really."
    assert uwuify(text, seed=42) == uwuify(text, seed=42)


def test_fenced_block_wins_over_inline_backticks():
    """The fence must be one protected span, not two inline-code spans."""
    text = "```\nlorem ipsum\n```"
    assert uwuify(text, seed=3) == text


def _faces_over_many_seeds(text="Hello. Hi. Hey.", seeds=400):
    """Collect every face the transform appends across a lot of dice rolls."""
    from uwulock.uwuify import FACES, KAOMOJI

    seen = set()
    for seed in range(seeds):
        out = uwuify(text, seed=seed)
        for face in FACES + KAOMOJI:
            if face.strip() in out:
                seen.add(face)
    return seen


def test_kaomoji_are_reachable():
    from uwulock.uwuify import KAOMOJI

    seen = _faces_over_many_seeds()
    assert seen & set(KAOMOJI), "no kaomoji ever appeared"


def test_ascii_faces_are_still_reachable():
    from uwulock.uwuify import FACES

    seen = _faces_over_many_seeds()
    assert seen & set(FACES), "adding kaomoji crowded out the ASCII faces"


def test_most_sentences_get_no_face():
    """Faces are a garnish; a face on every sentence is unreadable."""
    from uwulock.uwuify import FACES, KAOMOJI

    plain = 0
    trials = 300
    for seed in range(trials):
        out = uwuify("Hello.", seed=seed)
        if not any(face.strip() in out for face in FACES + KAOMOJI):
            plain += 1
    assert 0.5 < plain / trials < 0.85, f"{plain}/{trials} sentences went bare"


def test_kaomoji_survive_the_letter_rules():
    """Faces are appended after the substitutions, so no w-ification of them."""
    from uwulock.uwuify import KAOMOJI

    for seed in range(400):
        out = uwuify("Hello.", seed=seed)
        for face in KAOMOJI:
            if face.strip() in out:
                assert face in out, "a kaomoji came back mangled"
