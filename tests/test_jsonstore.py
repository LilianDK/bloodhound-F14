from datetime import date

from bloodhound_f14 import paths
from bloodhound_f14.items import Item, load_items, save_items
from bloodhound_f14.jsonstore import load_records, save_records


def test_missing_file_is_an_empty_list(tmp_path):
    assert load_records(tmp_path / "none.json", Item.from_dict) == []


def test_roundtrip_creates_folders_and_keeps_umlauts_readable(tmp_path):
    path = tmp_path / "data" / "items.json"
    items = [Item("risk", "Verzögerung", date(2026, 1, 2), "a.html")]
    save_records((i for i in items), path)
    assert "Verzögerung" in path.read_text(encoding="utf-8")
    assert load_records(path, Item.from_dict) == items


def test_default_file_follows_the_configured_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "ITEMS_FILE", tmp_path / "items.json")
    items = [Item("risk", "Late", date(2026, 1, 2), "a.html")]
    save_items(items)
    assert (tmp_path / "items.json").is_file() and load_items() == items
