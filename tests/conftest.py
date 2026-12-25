import pytest

from bloodhound_f14 import paths


@pytest.fixture(autouse=True)
def own_projects(tmp_path, monkeypatch):
    """No test reads or writes the projects of the working directory."""
    monkeypatch.setattr(paths, "PROJECTS_FILE", tmp_path / "projects.json")
    monkeypatch.setattr(paths, "DOCSI_PROJECTS_FILE", tmp_path / "docsi_projects.json")
