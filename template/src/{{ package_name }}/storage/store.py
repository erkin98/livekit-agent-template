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


def same_number(one: str, other: str) -> bool:
    """With or without the country code: "050 123 45 67" is "+994 50 123 45 67"."""
    # what people dial before a number at home: 0, or 8 before ten digits in Russia and Kazakhstan
    a, b = (re.sub(r"^0*(8(?=\d{10}$))?0*", "", re.sub(r"\D", "", n)) for n in (one, other))
    return a.endswith(b) or b.endswith(a)


class Store:
    def __init__(self, folder: str | Path = "data") -> None:
        self.path = Path(folder) / "records.db"

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(self.path, os.O_CREAT, 0o600))  # it holds names and numbers
        db = sqlite3.connect(self.path, timeout=2)
        db.execute("create table if not exists records (id text primary key, kind text, data text)")
        return db

    def save(self, draft: Draft) -> None:
        """The same draft twice keeps one record. A draft with a saved id changes that record."""
        row = (draft.id, draft.kind, json.dumps(draft.fields, ensure_ascii=False))
        with closing(self._open()) as db, db:
            db.execute("begin immediate")  # no other call may book between the look and the write
            if draft.kind == "booking" and self._taken(db, draft):
                raise AlreadyBooked
            db.execute(
                "insert into records (id, kind, data) values (?, ?, ?)"
                " on conflict(id) do update set data = excluded.data",
                row,
            )

    def _taken(self, db: sqlite3.Connection, draft: Draft) -> bool:
        others = "select data from records where kind = 'booking' and id != ?"
        mine = draft.fields
        return any(
            booked["when"] == mine["when"] and same_number(booked["phone"], mine["phone"])
            for booked in (json.loads(data) for (data,) in db.execute(others, (draft.id,)))
        )

    def records(self) -> list[dict[str, str]]:
        with closing(self._open()) as db:
            rows = db.execute("select kind, data from records order by rowid").fetchall()
        return [{"kind": kind, **json.loads(data)} for kind, data in rows]
