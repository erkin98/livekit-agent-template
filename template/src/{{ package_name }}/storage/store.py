"""The only code that writes."""

import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from ..agent.state import Draft


class AlreadyBooked(Exception):
    """Another record holds this phone number and time."""


def slot(draft: Draft) -> str | None:
    """What no two records may share. Only bookings have it."""
    if draft.kind != "booking":
        return None
    # ponytail: the last nine digits, so "050 123 45 67" and "+994 50 123 45 67" are one number
    return f"{re.sub(r'\D', '', draft.fields['phone'])[-9:]} {draft.fields['when']}"


class Store:
    def __init__(self, folder: str | Path = "data") -> None:
        self.path = Path(folder) / "records.db"

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(self.path, os.O_CREAT, 0o600))  # it holds names and numbers
        db = sqlite3.connect(self.path, timeout=2)
        db.execute(
            "create table if not exists records"
            " (id text primary key, kind text, data text, slot text unique)"
        )
        return db

    def save(self, draft: Draft) -> None:
        """The same draft twice keeps one record. A draft with a saved id changes that record."""
        row = (draft.id, draft.kind, json.dumps(draft.fields, ensure_ascii=False), slot(draft))
        try:
            with closing(self._open()) as db, db:
                db.execute(
                    "insert into records values (?, ?, ?, ?) on conflict(id)"
                    " do update set data = excluded.data, slot = excluded.slot",
                    row,
                )
        except sqlite3.IntegrityError as error:
            raise AlreadyBooked from error

    def records(self) -> list[dict[str, str]]:
        with closing(self._open()) as db:
            rows = db.execute("select kind, data from records order by rowid").fetchall()
        return [{"kind": kind, **json.loads(data)} for kind, data in rows]
