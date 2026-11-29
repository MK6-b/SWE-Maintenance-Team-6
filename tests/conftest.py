"""Shared fixtures for the characterization tests.

Library.py is kept exactly as the legacy baseline. Three things make it hard to test:
  * line 212 reads ``if name == "main":``. ``name`` is undefined, so a plain
    import raises NameError (CODE_SMELLS.md #23 / Q11). We define a builtin ``name``
    before importing, so the guard is simply False and main() doesn't start;
  * the module-global ``DB`` file name (line 3);
  * direct calls to ``datetime.now()`` (lines 117, 158).
The last two are replaced per test with monkeypatch.
"""
import builtins
import datetime as real_datetime

import pytest

builtins.name = "Library"  # must run before the import below

import Library as library  # noqa: E402

FIXED_NOW = real_datetime.datetime(2026, 11, 1, 10, 0, 0)


class FrozenDatetime(real_datetime.datetime):
    """datetime subclass whose now() is controlled by the test."""

    _now = FIXED_NOW

    @classmethod
    def now(cls, tz=None):
        return cls._now


class Clock:
    @property
    def now(self):
        return FrozenDatetime._now

    def set(self, value):
        FrozenDatetime._now = value

    def advance(self, **kwargs):
        FrozenDatetime._now = FrozenDatetime._now + real_datetime.timedelta(**kwargs)


@pytest.fixture
def clock(monkeypatch):
    FrozenDatetime._now = FIXED_NOW
    monkeypatch.setattr(library, "datetime", FrozenDatetime)
    return Clock()


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "library.db"
    monkeypatch.setattr(library, "DB", str(path))
    return path


@pytest.fixture
def db(db_path, clock):
    conn = library.setup()
    yield conn
    conn.close()


# ---------- small helpers that read/write the DB directly ----------

def add_book(db, book_id, title="Extra", author="Someone", copies=1):
    db.execute(
        "INSERT INTO books (id, title, author, total_copies) VALUES (?,?,?,?)",
        (book_id, title, author, copies),
    )
    db.commit()


def add_member(db, member_id, name="Test", status="ACTIVE"):
    db.execute("INSERT INTO members VALUES (?,?,?)", (member_id, name, status))
    db.commit()


def availability(db, book_id):
    """Copies of a book on the shelf: total copies minus open loans (MR-01)."""
    return db.execute(
        """SELECT total_copies - (SELECT COUNT(*) FROM loans
                                  WHERE book_id = ? AND returned = 0)
           FROM books WHERE id = ?""",
        (book_id, book_id),
    ).fetchone()[0]


def loans(db):
    return db.execute(
        "SELECT member_id, book_id, borrow_date, due_date, returned FROM loans ORDER BY id"
    ).fetchall()