from app.bot import media

PARAGRAPH = (
    "朝から雨だった。駅まで歩くのは面倒だったが、傘を差して出かけた。"
    "保育系の仕事をしていたけれど、そんなのは確認を怠った理由にはならないと思う。"
    "結局、電車は遅れていた。家に帰ってから、ゆっくりお茶を飲んだ。"
)


def test_a_passage_is_the_sentences_around_the_word_in_any_inflection():
    (passage,) = media.passages("怠る", [PARAGRAPH])
    assert "確認を怠った理由" in passage
    assert media.SHORTEST <= len(passage) <= media.LONGEST


def test_a_long_paragraph_is_cut_to_the_sentences_nearest_the_word():
    (passage,) = media.passages("怠る", ["前置きの文がここにある。" * 30 + "確認を怠ったのは私です。" + "後の文がここにある。" * 30])
    assert "怠った" in passage and len(passage) <= media.LONGEST


def test_a_line_too_short_to_read_as_writing_is_no_passage():
    assert list(media.passages("怠る", ["確認を怠った。"])) == []


def test_a_shared_kanji_alone_is_no_match():
    assert list(media.passages("補償", [PARAGRAPH.replace("確認を怠った", "保障と補足を考えた")])) == []


def test_a_list_of_names_is_not_prose():
    menu = "曖昧 ニュース 天気 スポーツ エンタメ 経済 国際 科学 文化 地域 特集 動画 写真 ランキング 検索 設定 ヘルプ"
    assert list(media.passages("曖昧", [menu])) == []


def test_markup_reads_as_one_line_of_text():
    assert media.text("<p>確認を<b>怠った</b>。<br>次の&amp;文。</p>") == "確認を怠った。 次の&文。"
