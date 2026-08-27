"""Tests for the style registry.

Every style shares the protection machinery, so the protection test runs
against all of them rather than trusting that a new one remembered to use it.
"""

import pytest

from uwulock import styles

PROTECTED_SAMPLES = [
    "https://example.com/really/long-url",
    "<@1234567890>",
    "<#1234567890>",
    "<:pepe:987654321>",
    "<t:1700000000:R>",
    "`inline code`",
    "```\nfenced block\n```",
]


@pytest.mark.parametrize("name", sorted(styles.STYLES))
@pytest.mark.parametrize("protected", PROTECTED_SAMPLES)
def test_every_style_leaves_markup_alone(name, protected):
    for seed in range(5):
        out = styles.apply_style(name, f"look at {protected} please", seed=seed)
        assert protected in out, f"{name} mangled {protected}"


@pytest.mark.parametrize("name", sorted(styles.STYLES))
def test_every_style_changes_something(name):
    """A style that returns its input is a bug, not a style."""
    assert styles.apply_style(name, "hello there friends", seed=1) != "hello there friends"


@pytest.mark.parametrize("name", sorted(styles.STYLES))
def test_every_style_handles_empty_input(name):
    assert styles.apply_style(name, "") == ""
    assert styles.apply_style(name, None) is None


def test_unknown_style_falls_back_instead_of_raising():
    """A renamed style must not break every message a locked user sends."""
    assert styles.resolve("no-such-style").name == styles.DEFAULT_STYLE
    assert styles.apply_style("no-such-style", "hello", seed=0)


def test_chaos_resolves_to_a_real_style():
    for _ in range(20):
        assert styles.resolve(styles.CHAOS).name in styles.STYLES


def test_chaos_is_offered_as_a_choice_but_is_not_a_style():
    names = [name for name, _ in styles.choices()]
    assert styles.CHAOS in names
    assert styles.CHAOS not in styles.STYLES


def test_vapor_is_full_width():
    assert styles.apply_style("vapor", "abc") == "ａｂｃ"


def test_clap_keeps_the_space_beside_protected_markup():
    """The space before a link must survive, or the text welds onto the URL."""
    out = styles.apply_style("clap", "go to https://example.com now")
    assert " https://example.com " in out


def test_clap_leaves_newlines_alone():
    assert styles.apply_style("clap", "one two\nthree four") == "one 👏 two\nthree 👏 four"


def test_smol_passes_through_what_it_cannot_shrink():
    out = styles.apply_style("smol", "hi!")
    assert out.endswith("!")


def test_mock_changes_case_without_changing_letters():
    out = styles.apply_style("mock", "hello there", seed=2)
    assert out.lower() == "hello there"
    assert out != "hello there"
