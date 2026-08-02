import sqlite3

import pytest

from app import sentences


def sentence(length):
    """A sentence containing 本, `length` characters long."""
    return "本" + "あ" * (length - 1)


def use_rows(monkeypatch, rows):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE sentences (id INTEGER PRIMARY KEY, jp TEXT, en TEXT)")
    db.executemany("INSERT INTO sentences (jp, en) VALUES (?, ?)", rows)
    monkeypatch.setattr(sentences, "DB", db)


def lengths_of(word="本", **kwargs):
    return [len(row["jp"]) for row in sentences.search(word, **kwargs)]


SPREAD_OF_LENGTHS = [8, 10, 12, 14, 16, 18, 20, 22, 24, 30]


@pytest.fixture(autouse=True)
def fake_db(monkeypatch):
    use_rows(monkeypatch, [(sentence(n), f"{n} characters") for n in SPREAD_OF_LENGTHS])


def test_quartiles_of_the_matching_lengths():
    assert sentences.anchors(sorted(SPREAD_OF_LENGTHS)) == [12, 18, 22]


def test_first_three_are_short_medium_and_long():
    assert lengths_of()[:3] == [12, 18, 22]


def test_the_list_keeps_alternating():
    assert lengths_of() == [12, 18, 22, 10, 16, 24, 14, 20, 30, 8]


def test_the_outlier_sinks():
    assert lengths_of()[-1] == 8


def test_translation_comes_along():
    assert sentences.search("本")[0]["en"] == "12 characters"


def test_limit():
    assert len(sentences.search("本", limit=4)) == 4


def test_no_matches():
    assert sentences.search("鯨") == []


def test_percent_is_literal():
    assert sentences.search("%") == []


def test_repeats_a_length_only_once_others_are_offered(monkeypatch):
    # Four sentences of one length, one a character short of it.
    use_rows(monkeypatch, [(sentence(18) + str(i), "en") for i in range(4)]
             + [(sentence(18), "en")])
    assert lengths_of() == [19, 18, 19, 19, 19]
