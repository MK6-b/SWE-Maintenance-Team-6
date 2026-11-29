"""Data-access layer for the Library Management System (MR-02).

All SQL lives in this module. The business layer in Library.py talks only to
the ``LibraryRepository`` interface, so replacing the database means writing one
new class that implements that interface. Library.py does not change.

Two implementations are provided:
  * ``SqliteLibraryRepository``: the production store (SQLite file).
  * ``InMemoryLibraryRepository``: a plain-Python store. It shows that the
    business layer runs unchanged on a different backend, and it is handy in tests.
"""
import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Iterator, List, Optional, Sequence, Tuple

LOAN_OPEN = 0
LOAN_RETURNED = 1

# (id, title, author, available_copies), the row shape search results use
BookRow = Tuple[int, str, str, int]


@dataclass(frozen=True)
class Member:
    id: str
    status: str


@dataclass(frozen=True)
class OpenLoan:
    id: int
    due_date: datetime


class LibraryRepository(ABC):
    """Everything the business layer needs from storage, and nothing more."""

    @abstractmethod
    def initialise(self, members: Sequence[tuple], books: Sequence[tuple]) -> None:
        """Create or upgrade the schema, then add seed rows that are missing."""

    @abstractmethod
    def transaction(self):
        """Context manager: one atomic, write-locked unit of work."""

    @abstractmethod
    def search_books(self, text: str) -> List[BookRow]:
        """Books whose title or author contains ``text``, as (id, title, author, available)."""

    @abstractmethod
    def find_member(self, member_id: str) -> Optional[Member]:
        ...

    @abstractmethod
    def available_copies(self, book_id: int) -> Optional[int]:
        """Copies on the shelf, or None if the book does not exist."""

    @abstractmethod
    def count_active_loans(self, member_id: str) -> int:
        ...

    @abstractmethod
    def add_loan(self, member_id: str, book_id: int,
                 borrow_date: datetime, due_date: datetime) -> None:
        ...

    @abstractmethod
    def find_open_loan(self, member_id: str, book_id: int) -> Optional[OpenLoan]:
        """The oldest open loan of this book by this member, if any."""

    @abstractmethod
    def close_loan(self, loan_id: int) -> None:
        ...


# ======================================================================
# SQLite implementation
# ======================================================================

CREATE_MEMBERS_TABLE = """
    CREATE TABLE IF NOT EXISTS members(
        id TEXT PRIMARY KEY,
        name TEXT,
        status TEXT
    )
"""

CREATE_BOOKS_TABLE = """
    CREATE TABLE IF NOT EXISTS books(
        id INTEGER PRIMARY KEY,
        title TEXT,
        author TEXT,
        total_copies INTEGER NOT NULL DEFAULT 1 CHECK (total_copies >= 1)
    )
"""

CREATE_LOANS_TABLE = """
    CREATE TABLE IF NOT EXISTS loans(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        member_id TEXT,
        book_id INTEGER,
        borrow_date TEXT,
        due_date TEXT,
        returned INTEGER
    )
"""

AVAILABLE_COPIES_SQL = f"""
    b.total_copies - (
        SELECT COUNT(*) FROM loans
        WHERE book_id = b.id AND returned = {LOAN_OPEN}
    )
"""


class SqliteLibraryRepository(LibraryRepository):
    def __init__(self, connection: sqlite3.Connection):
        self.db = connection

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.db:
            # Lock writes up front so two checkouts cannot take the last copy.
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def initialise(self, members, books):
        with self.transaction():
            self.db.execute(CREATE_MEMBERS_TABLE)
            self.db.execute(CREATE_BOOKS_TABLE)
            self.db.execute(CREATE_LOANS_TABLE)
            self._migrate_books()
            self.db.executemany(
                "INSERT OR IGNORE INTO members (id, name, status) VALUES (?, ?, ?)",
                members,
            )
            self.db.executemany(
                """INSERT OR IGNORE INTO books (id, title, author, total_copies)
                   VALUES (?, ?, ?, ?)""",
                books,
            )

    def _migrate_books(self):
        """MR-01: replace the legacy 0/1 ``available`` flag with ``total_copies``."""
        columns = self.db.execute("PRAGMA table_info(books)")
        if not any(column[1] == "available" for column in columns):
            return
        self.db.execute("ALTER TABLE books RENAME TO books_legacy")
        self.db.execute(CREATE_BOOKS_TABLE)
        self.db.execute("""
            INSERT INTO books (id, title, author, total_copies)
            SELECT id, title, author, 1 FROM books_legacy
        """)
        self.db.execute("DROP TABLE books_legacy")

    def search_books(self, text):
        pattern = "%" + text + "%"
        return self.db.execute(
            f"""SELECT b.id, b.title, b.author, {AVAILABLE_COPIES_SQL} AS available_copies
                FROM books AS b
                WHERE b.title LIKE ? OR b.author LIKE ?""",
            (pattern, pattern),
        ).fetchall()

    def find_member(self, member_id):
        row = self.db.execute(
            "SELECT id, status FROM members WHERE id = ?", (member_id,)
        ).fetchone()
        return Member(*row) if row else None

    def available_copies(self, book_id):
        row = self.db.execute(
            f"SELECT {AVAILABLE_COPIES_SQL} FROM books AS b WHERE b.id = ?", (book_id,)
        ).fetchone()
        return row[0] if row else None

    def count_active_loans(self, member_id):
        return self.db.execute(
            "SELECT COUNT(*) FROM loans WHERE member_id = ? AND returned = ?",
            (member_id, LOAN_OPEN),
        ).fetchone()[0]

    def add_loan(self, member_id, book_id, borrow_date, due_date):
        self.db.execute(
            """INSERT INTO loans (member_id, book_id, borrow_date, due_date, returned)
               VALUES (?, ?, ?, ?, ?)""",
            (member_id, book_id, borrow_date.isoformat(), due_date.isoformat(), LOAN_OPEN),
        )

    def find_open_loan(self, member_id, book_id):
        row = self.db.execute(
            """SELECT id, due_date FROM loans
               WHERE member_id = ? AND book_id = ? AND returned = ?
               ORDER BY id LIMIT 1""",
            (member_id, book_id, LOAN_OPEN),
        ).fetchone()
        return OpenLoan(row[0], datetime.fromisoformat(row[1])) if row else None

    def close_loan(self, loan_id):
        self.db.execute(
            "UPDATE loans SET returned = ? WHERE id = ?", (LOAN_RETURNED, loan_id)
        )


# ======================================================================
# In-memory implementation (proof that the backend is replaceable)
# ======================================================================

class InMemoryLibraryRepository(LibraryRepository):
    def __init__(self):
        self.members = {}   # id -> (name, status)
        self.books = {}     # id -> (title, author, total_copies)
        self.loans = []     # dicts: id, member_id, book_id, borrow_date, due_date, returned

    @contextmanager
    def transaction(self):
        # Plain Python objects in one process: roll back by restoring a snapshot.
        snapshot = [dict(loan) for loan in self.loans]
        try:
            yield
        except BaseException:
            self.loans = snapshot
            raise

    def initialise(self, members, books):
        for member_id, name, status in members:
            self.members.setdefault(member_id, (name, status))
        for book_id, title, author, copies in books:
            self.books.setdefault(book_id, (title, author, copies))

    def _open_loans(self, **match):
        return [loan for loan in self.loans
                if loan["returned"] == LOAN_OPEN
                and all(loan[key] == value for key, value in match.items())]

    def search_books(self, text):
        needle = text.lower()   # LIKE is case-insensitive for ASCII in SQLite
        return [
            (book_id, title, author, self.available_copies(book_id))
            for book_id, (title, author, _) in sorted(self.books.items())
            if needle in title.lower() or needle in author.lower()
        ]

    def find_member(self, member_id):
        if member_id not in self.members:
            return None
        return Member(member_id, self.members[member_id][1])

    def available_copies(self, book_id):
        if book_id not in self.books:
            return None
        return self.books[book_id][2] - len(self._open_loans(book_id=book_id))

    def count_active_loans(self, member_id):
        return len(self._open_loans(member_id=member_id))

    def add_loan(self, member_id, book_id, borrow_date, due_date):
        self.loans.append({
            "id": len(self.loans) + 1, "member_id": member_id, "book_id": book_id,
            "borrow_date": borrow_date, "due_date": due_date, "returned": LOAN_OPEN,
        })

    def find_open_loan(self, member_id, book_id):
        matches = self._open_loans(member_id=member_id, book_id=book_id)
        if not matches:
            return None
        return OpenLoan(matches[0]["id"], matches[0]["due_date"])

    def close_loan(self, loan_id):
        for loan in self.loans:
            if loan["id"] == loan_id:
                loan["returned"] = LOAN_RETURNED