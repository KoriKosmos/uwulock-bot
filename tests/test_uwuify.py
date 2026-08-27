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
