"""Which results were sent to docsi: data/transfers.json, and the last known docsi projects."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import asdict, dataclass
from datetime import datetime

from bloodhound_f14 import paths
from bloodhound_f14.jsonstore import DATA_LOCK, load_records, save_records


@dataclass(frozen=True)
class DocsiProject:
    """A docsi project the key may write to."""

    id: str  # id of the project in docsi
    name: str  # name of the project in docsi

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> DocsiProject:
        return cls(str(d["id"]), str(d["name"]))


@dataclass(frozen=True)
class Transfer:
    """State of one result for one docsi project."""

    item_id: str  # id of the result
    source: str  # document name of the meeting
    project: DocsiProject  # docsi project it was sent to
    sent: bool  # False: not transferred yet, can be retried
    at: datetime  # when it was sent or tried
    error: str = ""  # why docsi did not accept it

    def to_dict(self) -> dict:
        return {**asdict(self), "at": self.at.isoformat(timespec="seconds")}

    @classmethod
    def from_dict(cls, d: dict) -> Transfer:
        at = datetime.fromisoformat(d["at"])
        return cls(**{**d, "project": DocsiProject.from_dict(d["project"]), "at": at})


def load_transfers() -> list[Transfer]:
    """All transfers, sent and open."""
    return load_records(paths.TRANSFERS_FILE, Transfer.from_dict)


def record_transfers(transfers: Iterable[Transfer]) -> None:
    """Add transfers, replacing earlier ones of the same result and project."""
    new = {(t.item_id, t.project.id): t for t in transfers}
    with DATA_LOCK:
        others = [t for t in load_transfers() if (t.item_id, t.project.id) not in new]
        save_records([*others, *new.values()], paths.TRANSFERS_FILE)


def drop_transfers(source: str, keep: Collection[str] = ()) -> None:
    """Forget the transfers of a document, except those of the results in `keep`."""
    with DATA_LOCK:
        before = load_transfers()
        after = [t for t in before if t.source != source or t.item_id in keep]
        if after != before:
            save_records(after, paths.TRANSFERS_FILE)


def load_docsi_projects() -> list[DocsiProject]:
    """The projects docsi listed last."""
    return load_records(paths.DOCSI_PROJECTS_FILE, DocsiProject.from_dict)


def save_docsi_projects(projects: list[DocsiProject]) -> None:
    """Remember the projects, so results can be marked for sending while docsi is down."""
    with DATA_LOCK:
        save_records(projects, paths.DOCSI_PROJECTS_FILE)
