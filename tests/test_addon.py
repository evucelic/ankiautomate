import importlib.util

from anki.collection import Collection

from app import today

spec = importlib.util.spec_from_file_location("cards", "addon/cards.py")
cards = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cards)


def test_the_snapshot_holds_each_kinds_note_fields_in_a_shape_the_bot_takes(tmp_path):
    col = Collection(str(tmp_path / "collection.anki2"))
    for word in ("怠る", "補償"):
        note = col.new_note(col.models.by_name("Basic"))
        note["Front"], note["Back"] = word, ""
        col.add_note(note, col.decks.id("Default"))
    snapshot = cards.snapshot(col)
    col.close()
    assert today.checked(snapshot) is snapshot
    assert snapshot["cards"]["next"] == [{"Front": "怠る"}, {"Front": "補償"}]
    assert snapshot["cards"]["missed"] == snapshot["cards"]["due"] == []
    assert (cards.CARDS, cards.FIELD) == (today.CARDS, today.FIELD)
