import time

import httpx
import pytest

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
    assert media.text("<p>確認を<b>怠った</b>。次の&amp;文が<br>\n続く。</p>") == "確認を怠った。次の&文が続く。"


def test_a_pages_prose_is_its_sentences_without_headlines_and_menus():
    page = """<head><title>確認を怠るな！</title></head><nav><p>確認を怠る人へ。</p></nav>
        <h1>確認を怠った。</h1><ul><li>確認を怠るとは？</li></ul>
        <div>朝から雨だった。<br><br>傘を差して出かけた。</div><div>関連記事</div><p>確認を怠った（林）。（林）</p>"""
    assert [p for p in media.paragraphs(page) if p] == ["朝から雨だった。傘を差して出かけた。", "確認を怠った（林）。（林）"]


def test_short_paragraphs_are_joined_until_long_enough_to_read():
    line = "駅まで歩くのは面倒だったが、傘を差して出かけた。"
    first, second = media.paragraphs(f"<p>{line}</p>" * 8)[:2]
    assert (first, second) == (line * 5, line * 3)


def test_a_page_of_broken_tags_is_read_in_moments():
    start = time.perf_counter()
    media.paragraphs("<p " * 100_000)
    assert time.perf_counter() - start < 2


@pytest.fixture
def web(monkeypatch):
    """Pages by url, served in place of the web's."""
    pages = {}
    answer = lambda request: httpx.Response(200, headers={"content-type": "text/html"}, content=pages[str(request.url.copy_with(query=None))])
    monkeypatch.setattr(media, "CLIENT", httpx.Client(transport=httpx.MockTransport(answer)))
    return pages


def test_a_page_is_read_in_the_encoding_it_declares_itself(web):
    page = '<head><meta http-equiv="Content-Type" content="text/html; charset=Shift_JIS"></head><p>確認を怠った。</p>'
    web["https://example.com/"] = page.encode("shift_jis")
    assert "確認を怠った。" in media.article("https://example.com/")


def item(title, outlet):
    return (f"<item><title>{title} - {outlet}</title><link>{title}</link>"
            f"<pubDate>Tue, 22 Dec 2026 08:00:00 GMT</pubDate><source url=''>{outlet}</source></item>")


def test_articles_come_from_each_outlet_in_turn_each_title_once_until_enough(web, monkeypatch):
    web["https://news.google.com/rss/search"] = "".join([
        item("一", "朝日新聞"), item("二", "朝日新聞"), item("一", "ポータル"), item("三", "読売新聞"), item("四", "毎日新聞"),
    ]).encode()
    monkeypatch.setattr(media, "unwrapped", lambda link: link)
    monkeypatch.setattr(media, "article", lambda url: [] if url == "三" else [PARAGRAPH])
    found = list(media.google("怠る", "news"))
    assert [(c.title, c.source, c.votes, c.date) for c in found] == [
        ("一", "朝日新聞", None, "2026-12-22"), ("四", "毎日新聞", None, "2026-12-22"), ("二", "朝日新聞", None, "2026-12-22")]
    assert [c.title for c in media.google("怠る", "news", enough=2)] == ["一", "四"]


def test_an_article_without_the_word_leaves_hatenas_own_excerpt(web):
    web["https://b.hatena.ne.jp/q/%E6%80%A0%E3%82%8B"] = f"""<item rdf:about=''><title>題</title><link>https://example.com/</link>
        <description>{PARAGRAPH}</description><hatena:bookmarkcount>12</hatena:bookmarkcount><dc:date>2026-12-22T08:00:00Z</dc:date></item>""".encode()
    web["https://example.com/"] = "<p>会員だけが読める。</p>".encode()
    (found,) = media.hatena("怠る")
    assert "確認を怠った理由" in found.passage


def test_a_source_that_fails_leaves_the_others(monkeypatch):
    def broken(word):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(media, "SOURCES", (broken, lambda word: [word]))
    assert media.contexts("怠る") == ["怠る"]
