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


# Chosen to give every style something to bite on: letters to swap, case to
# flip, spaces to clap, a swear for Cap and "going to"/"you" for Logan. A new
# word-level style may need a word adding here.
PROBE = "You are going to love the damn thing, friend!"


@pytest.mark.parametrize("name", sorted(styles.STYLES))
def test_every_style_changes_something(name):
    """A style that returns its input untouched is a bug, not a style."""
    assert styles.apply_style(name, PROBE, seed=1) != PROBE


@pytest.mark.parametrize("name", ["cap", "logan"])
def test_word_level_styles_pass_through_what_they_do_not_rewrite(name):
    """Not every style touches every sentence, and that is the point.

    The character voices rewrite vocabulary rather than spelling, so a line
    with nothing to rewrite comes back as it was. Pinned so that nobody
    "fixes" it by making them mangle letters too.
    """
    plain = "the quick brown fox"
    assert styles.apply_style(name, plain, seed=1) == plain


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


# --- character voices -------------------------------------------------------


def test_hulk_drops_articles_and_the_copula():
    out = styles.apply_style("hulk", "the meeting is at three", seed=0)
    assert "THE" not in out.split()
    assert "IS" not in out.split()


def test_hulk_speaks_in_the_third_person():
    assert "HULK" in styles.apply_style("hulk", "I am angry", seed=0)


def test_hulk_does_not_leave_double_spaces_behind():
    """Dropping words leaves gaps; a message full of them looks broken."""
    out = styles.apply_style("hulk", "I am the one who is a friend of the team.", seed=0)
    assert "  " not in out


def test_batman_shouts_and_pauses():
    out = styles.apply_style("batman", "i will find them.", seed=0)
    assert out.startswith("I WILL FIND THEM...")


def test_cap_softens_profanity():
    out = styles.apply_style("cap", "what the hell is this damn thing", seed=0)
    assert "hell" not in out.lower()
    assert "damn" not in out.lower()


def test_cap_says_language_only_when_there_was_swearing():
    sworn = styles.apply_style("cap", "that is a damn shame. really.", seed=0)
    assert "Language!" in sworn
    clean = styles.apply_style("cap", "that is a shame. really.", seed=0)
    assert "Language!" not in clean


def test_cap_says_language_once_however_much_was_sworn():
    out = styles.apply_style("cap", "damn. hell. crap. shoot.", seed=0)
    assert out.count("Language!") == 1


def test_logan_drops_his_gs():
    out = styles.apply_style("logan", "stop talking and start fighting", seed=0)
    assert "talkin'" in out and "fightin'" in out


def test_logan_leaves_short_stems_alone():
    """"sing" and "bring" must not become "s'in" and "br'in"."""
    out = styles.apply_style("logan", "sing and bring", seed=0)
    assert "sing" in out and "bring" in out


def test_longest_swap_wins_over_its_prefix():
    """"you're" must not come back as "ya're"."""
    out = styles.apply_style("logan", "you're late", seed=0)
    assert "ya're" not in out


def test_character_tags_never_land_at_a_span_edge():
    """A tag appended where a span ends would weld onto the following link."""
    text = "that is a damn shame. see https://example.com now"
    for name in ("cap", "hulk", "batman", "logan"):
        for seed in range(30):
            out = styles.apply_style(name, text, seed=seed)
            assert " https://example.com" in out.lower(), f"{name} welded onto the URL"
