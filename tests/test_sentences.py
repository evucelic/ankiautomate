import sqlite3

import pytest

from app.web import sentences


def sentence(length):
    """A sentence containing 本, `length` characters long."""
    return "本" + "あ" * (length - 1)


def use_rows(monkeypatch, rows, tokens=()):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE sentences (id INTEGER PRIMARY KEY, jp TEXT, en TEXT)")
    db.execute("CREATE TABLE tokens (form TEXT, id INTEGER)")
    db.executemany("INSERT INTO sentences (jp, en) VALUES (?, ?)", rows)
    db.executemany("INSERT INTO tokens VALUES (?, ?)", tokens)
    monkeypatch.setattr(sentences, "DB", db)


def lengths_of(word="本", **kwargs):
    return [len(row["jp"]) for row in sentences.search(word, **kwargs)]


SPREAD_OF_LENGTHS = [8, 10, 12, 14, 16, 18, 20, 22, 24, 30]


@pytest.fixture(autouse=True)
def fake_db(monkeypatch):
    use_rows(monkeypatch, [(sentence(n), f"{n} characters") for n in SPREAD_OF_LENGTHS])


def test_quartiles_of_the_matching_lengths():
    assert sentences.anchors(sorted(SPREAD_OF_LENGTHS)) == [12, 18, 22]


def test_shown_shortest_first():
    assert lengths_of() == sorted(SPREAD_OF_LENGTHS)


def test_a_short_a_middling_and_a_long_are_chosen_first():
    # Ten will not fit in three, so 8 and 30 are trimmed and the quartiles of
    # what is left (14, 18, 22) are what survives.
    assert lengths_of(limit=3) == [14, 18, 22]


def test_the_next_three_widen_the_spread():
    assert lengths_of(limit=6) == [12, 14, 18, 20, 22, 24]


def test_everything_is_shown_when_it_fits():
    assert len(lengths_of(limit=40)) == len(SPREAD_OF_LENGTHS)


def test_the_extremes_go_when_there_is_more_than_room(monkeypatch):
    use_rows(monkeypatch, [(sentence(n), "en") for n in range(1, 13)])
    shown = lengths_of(limit=5)
    assert 1 not in shown and 12 not in shown


def test_translation_comes_along():
    assert sentences.search("本")[0]["en"] == "8 characters"


def test_limit():
    assert len(sentences.search("本", limit=4)) == 4


def test_no_matches():
    assert sentences.search("鯨") == []


def test_percent_is_literal():
    assert sentences.search("%") == []


STACKED = [("食器を重ねて運ぶ。", "She stacks the dishes.")]


@pytest.mark.parametrize("word", ["重ねる", "かさねる"])
def test_an_inflection_is_found_by_dictionary_form(monkeypatch, word):
    use_rows(monkeypatch, STACKED, tokens=[("重ねる", 1)])
    assert sentences.search(word)[0]["jp"] == "食器を重ねて運ぶ。"


def test_an_unindexed_query_matches_as_written(monkeypatch):
    use_rows(monkeypatch, STACKED)
    assert sentences.search("重ねて")[0]["en"] == "She stacks the dishes."


def test_a_length_repeats_only_once_others_are_offered(monkeypatch):
    # Four sentences of one length, one a character short of it.
    use_rows(monkeypatch, [(sentence(18) + str(i), "en") for i in range(4)]
             + [(sentence(18), "en")])
    assert lengths_of(limit=2) == [18, 19]
