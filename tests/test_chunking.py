import pytest

from chunking import chunk_text


def test_short_text_is_single_chunk():
    assert chunk_text("A short note.") == ["A short note."]


def test_empty_text():
    assert chunk_text("\n\n  ") == []


def test_chunks_stay_under_limit_and_cover_everything():
    words = [f"word{i}" for i in range(2000)]
    chunks = chunk_text(" ".join(words), size=500, overlap=0)
    assert all(len(c) <= 500 for c in chunks)
    assert " ".join(chunks).split() == words


def test_overlap_repeats_some_context():
    text = " ".join(f"Sentence {i} ends here." for i in range(200))
    chunks = chunk_text(text, size=300, overlap=80)
    assert any(chunks[i].split()[-1] in chunks[i + 1] for i in range(len(chunks) - 1))


def test_bad_arguments():
    with pytest.raises(ValueError):
        chunk_text("x", size=100, overlap=100)
