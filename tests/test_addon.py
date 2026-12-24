import importlib.util

from anki.collection import Collection

from app.bot import today

spec = importlib.util.spec_from_file_location("cards", "addon/cards.py")
cards = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cards)


def test_the_snapshot_holds_each_kinds_decks_and_note_fields_in_a_shape_the_bot_takes(tmp_path, monkeypatch):
    monkeypatch.setattr(cards, "PER_DECK", 2)
    col = Collection(str(tmp_path / "collection.anki2"))
    for word, deck in (("怠る", "Default"), ("補償", "Default"), ("給付", "Default"), ("旧譜", "Default"), ("消費", "N3")):
        note = col.new_note(col.models.by_name("Basic"))
        note["Front"], note["Back"] = word, "<div>to <b>neglect</b></div><style>b { }</style>" if word == "怠る" else ""
        col.add_note(note, col.decks.id(deck))
    card = col.sched.getCard()
    card.start_timer()
    col.sched.answerCard(card, 3)
    snapshot = cards.snapshot(col)
    col.close()
    assert today.checked(snapshot) is snapshot
    assert snapshot["cards"]["new"] == [
        {"deck": "Default", "fields": {"Front": "補償"}},
        {"deck": "Default", "fields": {"Front": "給付"}},
        {"deck": "N3", "fields": {"Front": "消費"}},
    ]
    # Answered once, still learning: due again today.
    assert snapshot["cards"]["recent"] == snapshot["cards"]["due"] == [{"deck": "Default", "fields": {"Front": "怠る", "Back": "to neglect"}}]
    assert (snapshot["stats"]["reviews"][-2:], snapshot["stats"]["added"][-2:]) == ([0, 1], [0, 5])
    assert (cards.CARDS, cards.FIELD, cards.DAYS) == (today.CARDS, today.FIELD, today.DAYS)


def test_a_yomitan_glossary_goes_as_its_meanings_alone():
    glossary = ('<div class="yomitan-glossary"><span data-sc-content="part-of-speech-info">noun</span>'
                '<ul data-sc-content="glossary"><li>bay</li><li>gulf</li></ul><div data-sc-content="example-sentence">'
                '湾に注ぐ</div><ul data-sc-content="glossary"><li>inlet</li></ul></div>')
    assert cards.text(glossary) == "bay, gulf; inlet"
