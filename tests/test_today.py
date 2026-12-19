import pytest

from app import media, today
from app.media import Context

TAKOBOTO = {"Japanese": "怠る", "Reading": "おこたる", "Meaning": "to neglect"}
KANJI = {"Kanji": "怠", "Onyomi": "タイ", "English": "neglect"}
CORE = {"Vocabulary-Kanji": "補償", "Vocabulary-Kana": "ほしょう", "Vocabulary-English": "compensation"}


def context(passage, votes, unit="likes"):
    return Context(passage, "Bluesky", "", f"https://example.com/{passage}", votes, unit)


def test_a_field_loses_markup_and_keeps_its_words_apart():
    assert today.clean("to neglect;<br>to be careless&nbsp;") == "to neglect; to be careless"


def test_a_word_loses_its_furigana():
    assert today.bare(today.clean("<b> 現[あらわ]</b>れる")) == "現れる"


def test_words_come_from_any_vocabulary_note_type_the_urgent_kinds_first():
    snapshot = {"synced": 0, "cards": {"due": [CORE], "missed": [TAKOBOTO]}}
    assert today.words(snapshot) == [
        {"word": "怠る", "kind": "missed", "reading": "おこたる", "meaning": "to neglect"},
        {"word": "補償", "kind": "due", "reading": "ほしょう", "meaning": "compensation"},
    ]


def test_a_kanji_card_and_a_word_seen_already_give_no_word():
    snapshot = {"synced": 0, "cards": {"missed": [KANJI, TAKOBOTO], "due": [TAKOBOTO]}}
    assert [w["word"] for w in today.words(snapshot)] == ["怠る"]


def test_a_word_in_kanji_goes_before_one_in_kana_alone():
    kana = {"Japanese": "ところ"}
    snapshot = {"synced": 0, "cards": {"due": [kana, CORE, TAKOBOTO]}}
    assert [w["word"] for w in today.words(snapshot)] == ["補償", "怠る"]


def test_recent_words_are_matched_by_their_dictionary_form():
    assert today.recent({"synced": 0, "cards": {"recent": [CORE, KANJI]}}) == {"補償"}


STATS = {"cutoff": 86400, "reviews": [0] * today.DAYS, "added": [0] * today.DAYS}


def test_a_snapshot_of_the_add_ons_shape_is_taken():
    snapshot = {"synced": 1.5, "cards": {"recent": [CORE], "next": []}, "stats": STATS}
    assert today.checked(snapshot) is snapshot


@pytest.mark.parametrize("snapshot", [
    [],
    {"cards": {}, "stats": STATS},
    {"synced": 0, "cards": {"secrets": []}, "stats": STATS},
    {"synced": 0, "cards": {"due": [{"Japanese": 1}]}, "stats": STATS},
    {"synced": 0, "cards": {"due": [{"Japanese": "x" * 201}]}, "stats": STATS},
    {"synced": 0, "cards": {"due": [CORE] * 201}, "stats": STATS},
    {"synced": 0, "cards": {}},
    {"synced": 0, "cards": {}, "stats": {**STATS, "reviews": [0] * 5}},
    {"synced": 0, "cards": {}, "stats": {**STATS, "added": [-1] * today.DAYS}},
])
def test_anything_else_is_refused(snapshot):
    with pytest.raises(ValueError):
        today.checked(snapshot)


def test_the_days_since_the_snapshot_count_as_none():
    stats = {**STATS, "reviews": [0] * (today.DAYS - 1) + [7]}
    assert today.history(stats, 86399)["reviews"][-1] == 7
    assert today.history(stats, 86400 + 3600)["reviews"][-2:] == [7, 0]
    assert len(today.history(stats, 10 * 86400)["added"]) == today.DAYS


@pytest.mark.parametrize("reviews, run", [
    ([0, 3, 5, 2], 3),
    ([3, 5, 2, 0], 3),
    ([3, 0, 2, 0], 1),
    ([3, 5, 0, 0], 0),
    ([1, 1, 1, 1], 4),
])
def test_the_streak_runs_through_today_or_yesterday_before_todays_first_review(reviews, run):
    assert today.streak(reviews) == run


def test_likes_on_a_post_beat_bookmarks_of_a_thinner_page():
    liked = context("頑なに断られたなら諦めてよ。", 1000)
    bookmarked = context("会議中のことを頑なに認めない部下", 50, "bookmarks")
    assert today.ranked("頑なに", [bookmarked, liked]) == [liked, bookmarked]


def test_a_passage_holding_other_studied_words_ranks_higher():
    plain = context("点検を怠った方のミスだ。", 100)
    both = context("補償の確認を怠った会社だ。", 100)
    assert today.ranked("怠る", [plain, both], {"怠る", "補償"})[0] == both


def test_a_substantial_passage_beats_a_short_one_as_popular():
    short = context("確認を怠った。", 100)
    full = context("朝から点検の予定だったのに、担当者が確認を怠ったせいで工場の機械が止まり、" * 4, 100)
    assert today.ranked("怠る", [short, full]) == [full, short]


def test_a_page_gives_one_passage_its_best():
    best = context("確認を怠った。", 9)
    other = media.Context("点検を怠った。", "Bluesky", "", best.url, 5, "likes")
    assert today.ranked("怠る", [other, best]) == [best]


def test_politics_ranks_below_an_everyday_passage_as_popular():
    politics = context("総理は説明を怠った。", 100)
    everyday = context("宿題を怠った。", 100)
    assert today.ranked("怠る", [politics, everyday]) == [everyday, politics]


def test_the_word_is_bold_in_whatever_form_it_takes():
    assert today.marked("怠る", "確認を怠った<理由>") == "確認を<b>怠っ</b>た&lt;理由&gt;"


def test_other_studied_words_are_underlined():
    assert today.marked("怠る", "補償の確認を怠った。", {"補償"}) == "<u>補償</u>の確認を<b>怠っ</b>た。"
