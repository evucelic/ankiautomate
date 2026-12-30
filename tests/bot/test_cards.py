from anki.collection import Collection

from app.bot import cards


def test_the_snapshot_holds_each_kinds_decks_and_note_fields(tmp_path, monkeypatch):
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
    assert snapshot["cards"]["new"] == [
        {"deck": "Default", "answers": [0, 0, 0, 0], "fields": {"Front": "補償"}},
        {"deck": "Default", "answers": [0, 0, 0, 0], "fields": {"Front": "給付"}},
        {"deck": "N3", "answers": [0, 0, 0, 0], "fields": {"Front": "消費"}},
    ]
    # learning, due again today
    assert snapshot["cards"]["recent"] == snapshot["cards"]["due"] == [
        {"deck": "Default", "answers": [0, 0, 1, 0], "fields": {"Front": "怠る", "Back": "to neglect"}}]
    assert snapshot["cards"]["hard"] == []
    assert (snapshot["stats"]["reviews"][-2:], snapshot["stats"]["added"][-2:]) == ([0, 1], [0, 5])


def test_cards_marked_hard_are_a_kind_of_their_own_with_the_most_marked_first(tmp_path):
    col = Collection(str(tmp_path / "collection.anki2"))
    for word, eases in (("怠る", [2]), ("補償", [3]), ("給付", [1, 2, 2])):
        note = col.new_note(col.models.by_name("Basic"))
        note["Front"] = word
        col.add_note(note, 1)
        for ease in eases:
            card = note.cards()[0]
            card.start_timer()
            col.sched.answerCard(card, ease)
    found = cards.snapshot(col)["cards"]
    col.close()
    assert [(card["fields"]["Front"], card["answers"]) for card in found["hard"]] == [("給付", [1, 2, 0, 0]), ("怠る", [0, 1, 0, 0])]
    assert [card["fields"]["Front"] for card in found["due"]] == ["補償"]


def test_a_yomitan_glossary_goes_as_its_meanings_alone():
    glossary = ('<div class="yomitan-glossary"><span data-sc-content="part-of-speech-info">noun</span>'
                '<ul data-sc-content="glossary"><li>bay</li><li>gulf</li></ul><div data-sc-content="example-sentence">'
                '湾に注ぐ</div><ul data-sc-content="glossary"><li>inlet</li></ul></div>')
    assert cards.text(glossary) == "bay, gulf; inlet"
