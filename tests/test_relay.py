"""Tests for the parts of the relay that do not need a live Discord."""

from uwulock.relay import split_content


def test_short_content_is_one_chunk():
    assert split_content("hello") == ["hello"]


def test_empty_content_is_no_chunks():
    """A caller with no text and no files has nothing to send."""
    assert split_content("") == []


def test_long_content_is_split_under_the_limit():
    chunks = split_content("a" * 5000, limit=2000)
    assert len(chunks) == 3
    assert all(len(chunk) <= 2000 for chunk in chunks)
    assert "".join(chunks) == "a" * 5000


def test_split_prefers_newlines():
    text = "\n".join(["line"] * 100)
    chunks = split_content(text, limit=50)
    assert all(not chunk.startswith("\n") for chunk in chunks)
    assert all(chunk.strip() for chunk in chunks)


def test_split_falls_back_to_spaces():
    text = " ".join(["word"] * 100)
    chunks = split_content(text, limit=50)
    # No chunk may end mid-word, so every chunk is whole words.
    for chunk in chunks:
        assert all(part == "word" for part in chunk.split())


def test_unbreakable_text_is_split_at_the_limit():
    """A 5000-character URL still has to go out somehow."""
    chunks = split_content("x" * 120, limit=50)
    assert [len(c) for c in chunks] == [50, 50, 20]


def test_no_content_is_lost():
    text = "some words here\nand a newline\n" * 40
    assert "".join(split_content(text, limit=64)).replace("\n", "") == text.replace("\n", "")
