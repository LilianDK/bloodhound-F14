from bloodhound_f14 import demo, paths
from bloodhound_f14.items import load_findings, load_items, load_meetings


def test_seed_demo(tmp_path, monkeypatch):
    for name in ("PROCESSED_FILE", "ITEMS_FILE", "MEETINGS_FILE", "FINDINGS_FILE"):
        monkeypatch.setattr(paths, name, tmp_path / f"{name.lower()}.json")
    monkeypatch.setattr(paths, "STORE_DIR", tmp_path / "store")
    demo.seed_demo()
    items = {i.id for i in load_items(paths.ITEMS_FILE)}
    assert len(load_meetings(paths.MEETINGS_FILE)) == 15
    findings = load_findings(paths.FINDINGS_FILE)
    assert all(set(f.item_ids) <= items for f in findings)
    assert any(f.cross_topic and f.kind == "relation" for f in findings)
    # every processed document has its original in the store, with the quoted passages
    assert len(list((tmp_path / "store").iterdir())) == 16
    kickoff = (tmp_path / "store" / "kickoff.html").read_text()
    assert "PostgreSQL will be our main database" in kickoff
    assert all(i.quote for i in load_items(paths.ITEMS_FILE))
