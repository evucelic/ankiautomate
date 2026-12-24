import sys

import pytest

sys.path.insert(0, "scripts")

import build_grammar  # noqa: E402

from app.web import grammar
from app.web.grammar import build, name, pattern

TITLES = [
    ("A が いちばん～ (A ga ichiban～)", "A が いちばん～"),
    ("～うちに (〜uchi ni)", "～うちに"),
    ("A とか B とか", "A とか B とか"),
    ("Noun + 中 (Noun + ちゅう)", "Noun + 中"),
    ("そんな (sonna) + Noun", "そんな + Noun"),
]


@pytest.mark.parametrize("title,expected", TITLES)
def test_name_strips_readings_and_romaji(title, expected):
    assert name(title) == expected


PATTERNS = [
    ("A が いちばん～", "がいちばん"),
    ("～うちに", "うちに"),
    ("A。おまけに B。", "おまけに"),
    ("そんな + Noun", "そんな"),
]


@pytest.mark.parametrize("grammar_name,expected", PATTERNS)
def test_pattern_keeps_only_the_literal_text(grammar_name, expected):
    assert pattern(grammar_name) == expected


SHIMAU = {
    "grammar": "～てしまう",
    "meaning": "Completion; regret; unintended action.",
    "formation": "Verb て-form + しまう",
    "level": "N4",
    "pattern": "てしまう",
    "kana": "てしまう",
    "source": "Hanabira",
    "examples": [{"jp": "宿題を忘れてしまった。", "en": "I forgot my homework."}],
    "explanations": [{"meaning": "うっかり～してしまう"}],
}


@pytest.fixture(autouse=True)
def points(monkeypatch):
    monkeypatch.setattr(grammar, "POINTS", [SHIMAU])


@pytest.mark.parametrize("q", ["てしまう", "～てしまう", "te shimau", "Regret", "うっかり"])
def test_search_by_japanese_or_meaning(q):
    assert grammar.search(q) == [SHIMAU]


def test_search_misses():
    assert grammar.search("うちに") == []


KIRAI = dict(SHIMAU, grammar="Verbる 嫌いがある", pattern="る嫌いがある", kana="るきらいがある")


@pytest.mark.parametrize("q", ["きらいがある", "嫌いがある"])
def test_search_meets_the_query_in_kana(q, monkeypatch):
    monkeypatch.setattr(grammar, "POINTS", [KIRAI])
    assert grammar.search(q) == [KIRAI]


def test_build_fills_the_five_fields():
    built = build(SHIMAU, SHIMAU["examples"])
    assert built["Grammar"] == "～てしまう"
    assert built["Meaning"] == "Completion; regret; unintended action."
    assert built["Formation"] == "Verb て-form + しまう"
    assert "<b>宿題[しゅくだい]</b>" in built["Sentence_Japanese"]
    assert built["Sentence_English"] == "I forgot my homework."


def test_build_without_a_sentence():
    built = build(SHIMAU)
    assert built["Sentence_Japanese"] == ""
    assert built["Sentence_English"] == ""


def test_several_sentences_stand_apart_each_with_its_nuance():
    sentences = [
        {"jp": "宿題を忘れてしまった。", "en": "I forgot my homework.", "note": "regret"},
        {"jp": "全部食べてしまった。", "en": "I ate it all.", "note": " "},
    ]
    built = build(SHIMAU, sentences)
    assert built["Sentence_Japanese"].count("<br><br>") == 1
    assert built["Sentence_English"] == "I forgot my homework. [regret]<br><br>I ate it all."


# DoJG is parsed at build time; the app only reads the result.

BODY = """文法項目 | くらい | 基本
 [解説]
  Approximate quantity or extent.

 [意味]
 Approximately; about

 [例文A]
 (ks).　東京から九時間くらいかかる。
 It's about nine hours from Tokyo.

 [接続]
 (i) Number-counter | くらい | |
 | 四冊くらい | About four volumes |
(ii) Interrogative pronoun | | |
"""


def test_a_section_stops_at_the_next_heading():
    assert build_grammar.section(BODY, "意味") == "Approximately; about"
    assert build_grammar.section(BODY, "解説") == "Approximate quantity or extent."


def test_a_missing_section_is_empty():
    assert build_grammar.section(BODY, "備考") == ""


def test_a_numbered_example_takes_the_line_under_it_as_its_translation():
    assert build_grammar.pairs(build_grammar.section(BODY, "例文A")) == [
        {"jp": "東京から九時間くらいかかる。", "en": "It's about nine hours from Tokyo."}
    ]


def test_the_connection_table_gives_one_rule_a_line():
    assert build_grammar.formation(BODY) == "Number-counter + くらい\nInterrogative pronoun"


UNNUMBERED = """ [接続]
Vinformal past | ほうがいい | |
 | 話したほうがいい | Had better talk |
"""


def test_an_unnumbered_table_takes_the_rows_that_fill_the_first_column():
    assert build_grammar.formation(UNNUMBERED) == "Vinformal past + ほうがいい"


def test_an_entry_is_its_content_joined():
    record = [""] * 8
    record[build_grammar.CONTENT] = ["食べ", "ようが食べまいが"]
    assert build_grammar.entry(record) == "食べようが食べまいが"


def test_markup_and_padding_come_off_an_example():
    dirty = {"jp": "私<span class=x>だ</span>。", "en": "It  <b>is</b> me."}
    assert build_grammar.clean(dirty) == {"jp": "私だ。", "en": "It is me."}


def test_a_multi_rule_formation_reaches_the_card_as_breaks():
    point = dict(SHIMAU, formation="Verb + しまう\nVerb + ちゃう")
    assert build(point)["Formation"] == "Verb + しまう<br>Verb + ちゃう"


def test_a_point_is_taken_whatever_its_placeholders():
    names = ["～せい", "～おかげ", "せいか", "に"]
    assert grammar.taken("せいで", names) == ["～せい"]
    assert grammar.taken("～せいで", ["せいでも"]) == ["せいでも"]


def test_the_first_of_a_repeated_heading_wins():
    body = "意味\n～が原因で\n例文\n雨のせいで寒い。\n「せい」シリーズ\n意味\n他の文型"
    found = build_grammar.headed(body, r"(?m)^(意味|例文)\s*$")
    assert found["意味"] == "～が原因で"


def test_a_usage_in_the_title_becomes_each_examples_nuance():
    record = [""] * 8
    record[build_grammar.EXPRESSION] = "〜くらい③（程度）"
    record[build_grammar.CONTENT] = [
        {"type": "structured-content", "content": [
            "〜くらい③（程度）｜日本語能力試験　JLPT　N３\n【意味】\n程度を言う\n",
            {"tag": "a", "href": "https://example.com/kurai", "content": "link"},
        ]}
    ]
    sections = {"意味": "程度を言う"}
    built = build_grammar.japanese(
        "絵でわかる", record, sections, "程度を言う", "", [{"jp": "涙が出るくらいうれしい", "en": ""}]
    )
    assert built["grammar"] == "〜くらい"
    assert built["level"] == "N3"
    assert built["examples"][0]["note"] == "程度"
    assert built["explanations"][0]["url"] == "https://example.com/kurai"


def test_the_point_spelled_as_asked_comes_first(monkeypatch):
    mentions = dict(SHIMAU, grammar="ようだ", pattern="ようだ", kana="ようだ",
                    explanations=[{"meaning": "～によって違う"}])
    yotte = dict(SHIMAU, grammar="によって", pattern="によって", kana="によって")
    monkeypatch.setattr(grammar, "POINTS", [mentions, yotte])
    assert grammar.search("～によって") == [yotte, mentions]


def test_the_formation_leads_with_the_japanese_one():
    point = dict(SHIMAU, explanations=[
        {"meaning": "", "formation": "Vて＋しまう"},
        {"meaning": "", "formation": "Vて＋しまう／ちゃう"},
    ])
    assert build(point)["Formation"] == "Vて＋しまう<br><br>Verb て-form + しまう"
