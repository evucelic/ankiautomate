import pytest

from app.core.furigana import index_form, index_forms, markup, sentence_kana, sentence_markup
from app.web.fields import short_pos

WORDS = [
    ("夜", "ヨル", "<b>夜[よる]</b>"),
    ("銀行", "ギンコウ", "<b>銀行[ぎんこう]</b>"),
    ("預け", "アズケ", "<b>預[あず]</b>け"),
    ("編ん", "アン", "<b>編[あ]</b>ん"),
    ("現れ", "アラワレ", "<b>現[あらわ]</b>れ"),
    ("温める", "アタタメル", "<b>温[あたた]</b>める"),
    ("間違い", "マチガイ", "<b>間違[まちが]</b>い"),
    ("可愛い", "カワイイ", "<b>可愛[かわい]</b>い"),
    ("申し込み", "モウシコミ", "<b>申[もう]</b>し<b>込[こ]</b>み"),
    ("食べ物", "タベモノ", "<b>食[た]</b>べ<b>物[もの]</b>"),
    ("引っ越し", "ヒッコシ", "<b>引[ひ]</b>っ<b>越[こ]</b>し"),
    ("立ち上がる", "タチアガル", "<b>立[た]</b>ち<b>上[あ]</b>がる"),
    ("ご飯", "ゴハン", "ご<b>飯[はん]</b>"),
    ("お母さん", "オカアサン", "お<b>母[かあ]</b>さん"),
    ("人々", "ヒトビト", "<b>人々[ひとびと]</b>"),
    ("大人", "オトナ", "<b>大人[おとな]</b>"),
    ("セーター", "セーター", "セーター"),
    ("は", "ハ", "は"),
    ("。", "", "。"),
    ("食べる", "タ", "<b>食べる[た]</b>"),
    ("８万", "ハチマン", "<b>８万[はちまん]</b>"),
    ("2時間", "ニジカン", "<b>2時間[にじかん]</b>"),
    ("聞き取り", "キキトリ", "<b>聞[き]</b>き<b>取[と]</b>り"),
    ("言い争い", "イイアラソイ", "<b>言[い]</b>い<b>争[あらそ]</b>い"),
]


@pytest.mark.parametrize("surface,kana,expected", WORDS)
def test_markup(surface, kana, expected):
    assert markup(surface, kana) == expected


def test_sentence_markup():
    assert sentence_markup("夜の空に星が現れ始めた。") == (
        "<b>夜[よる]</b>の<b>空[そら]</b>に<b>星[ほし]</b>が"
        "<b>現[あらわ]</b>れ<b>始[はじ]</b>めた。"
    )


def test_sentence_markup_leaves_kana_alone():
    assert sentence_markup("あのセーター、もう編んじゃった？") == (
        "あのセーター、もう<b>編[あ]</b>んじゃった？"
    )


COMPOUNDS = [
    ("日曜日は忙しい。", "<b>日曜日[にちようび]</b>は<b>忙[いそが]</b>しい。"),
    ("生年月日を書いてください。", "<b>生年月日[せいねんがっぴ]</b>を<b>書[か]</b>いてください。"),
    ("自動車の免許を取った。", "<b>自動車[じどうしゃ]</b>の<b>免許[めんきょ]</b>を<b>取[と]</b>った。"),
]


@pytest.mark.parametrize("sentence,expected", COMPOUNDS)
def test_sentence_markup_keeps_compounds_whole(sentence, expected):
    assert sentence_markup(sentence) == expected


@pytest.mark.parametrize("number", ["10", "200", "６０"])
def test_a_long_number_stays_in_digits(number):
    assert sentence_markup(f"{number}万円") == f"{number}<b>万[まん]</b><b>円[えん]</b>"
    assert sentence_kana(f"{number}万円") == f"{number}まんえん"


def test_known_words_stay_bare():
    assert sentence_markup("私は学生です。", known={"私"}) == "私は<b>学生[がくせい]</b>です。"


def test_known_matches_the_dictionary_form():
    assert sentence_markup("彼は行った。", known={"行く"}) == "<b>彼[かれ]</b>は行った。"


@pytest.mark.parametrize("written", ["いちば", "イチバ"])
def test_override_replaces_the_tokenizer_reading(written):
    assert sentence_markup("市場へ行く。", overrides={"市場": written}).startswith(
        "<b>市場[いちば]</b>"
    )


@pytest.mark.parametrize("written", ["いちば", "イチバ"])
def test_override_reaches_sentence_kana(written):
    assert sentence_kana("市場へ行く。", overrides={"市場": written}) == "いちばへいく。"


def test_sentence_kana():
    assert sentence_kana("彼は多額のお金を銀行に預けた。") == (
        "かれはたがくのおかねをぎんこうにあずけた。"
    )


def test_sentence_kana_keeps_katakana():
    assert sentence_kana("チンして温めるだけですから。") == "チンしてあたためるだけですから。"


def test_index_forms_holds_the_compound_and_its_parts():
    assert {"新聞社", "新聞", "社"} <= index_forms("新聞社の記者。")


def test_index_forms_are_dictionary_forms():
    assert "重ねる" in index_forms("食器を重ねて運ぶ。")


@pytest.mark.parametrize(
    "word,form", [("重ねる", "重ねる"), ("かさねる", "重ねる"), ("とても", "迚も")]
)
def test_index_form_unifies_spellings(word, form):
    assert index_form(word) == form


def test_index_form_of_more_than_one_token():
    assert index_form("重ねて") is None


POS_CASES = [
    ("noun (common) (futsuumeishi)", "noun"),
    (
        "noun (common) (futsuumeishi); noun or participle which takes the aux. verb suru; "
        "transitive verb",
        "noun, suru verb, transitive verb",
    ),
    ("Ichidan verb; intransitive verb", "verb, intransitive verb"),
    ("Godan verb with 'mu' ending; transitive verb", "verb, transitive verb"),
    ("Godan verb with 'ru' ending; Ichidan verb", "verb"),
    ("adjectival nouns or quasi-adjectives (keiyodoshi)", "na-adjective"),
    ("adverb (fukushi)", "adverb"),
]


@pytest.mark.parametrize("jmdict,expected", POS_CASES)
def test_short_pos(jmdict, expected):
    assert short_pos(jmdict) == expected
