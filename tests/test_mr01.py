import io
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

import Library


class MultipleCopiesTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        temp_dir = self.resources.enter_context(tempfile.TemporaryDirectory())
        self.work_dir = Path(temp_dir)
        self.db_path = self.work_dir / "library.db"
        self.resources.enter_context(patch.object(Library, "DB", self.db_path))
        self.output = self.resources.enter_context(redirect_stdout(io.StringIO()))

    def open_database(self):
        return self.resources.enter_context(closing(Library.setup()))

    def stock(self, db):
        return Library.search_books(db, "Clean Code")[0][3]

    def test_checkout_stops_at_zero_and_return_restores_one_copy(self):
        db = self.open_database()
        self.assertEqual(self.stock(db), 3)
        self.assertTrue(Library.borrow(db, "S1", 1))
        self.assertEqual(self.stock(db), 2)
        self.assertTrue(Library.borrow(db, "S2", 1))
        self.assertTrue(Library.borrow(db, "S2", 1))
        self.assertEqual(self.stock(db), 0)
        self.assertFalse(Library.borrow(db, "S1", 1))
        self.assertIn("Book is unavailable", self.output.getvalue())
        self.assertTrue(Library.return_book(db, "S1", 1))
        self.assertFalse(Library.return_book(db, "S1", 1))
        self.assertEqual(self.stock(db), 1)
        self.assertTrue(Library.borrow(db, "S1", 1))
        self.assertEqual(self.stock(db), 0)

    def test_return_closes_only_the_earliest_open_loan(self):
        db = self.open_database()
        self.assertTrue(Library.borrow(db, "S1", 1))
        self.assertTrue(Library.borrow(db, "S1", 1))
        loan_ids = db.execute("SELECT id FROM loans ORDER BY id").fetchall()
        self.assertTrue(Library.return_book(db, "S1", 1))
        self.assertEqual(
            db.execute("SELECT id, returned FROM loans ORDER BY id").fetchall(),
            [(loan_ids[0][0], 1), (loan_ids[1][0], 0)],
        )
        self.assertEqual(self.stock(db), 2)

    def test_migrates_legacy_catalog_and_keeps_existing_loans(self):
        with closing(sqlite3.connect(self.db_path)) as legacy:
            legacy.executescript("""
                CREATE TABLE books (
                    id INTEGER PRIMARY KEY, title TEXT, author TEXT, available INTEGER
                );
                CREATE TABLE loans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, member_id TEXT, book_id INTEGER,
                    borrow_date TEXT, due_date TEXT, returned INTEGER
                );
                INSERT INTO books VALUES (1, 'Clean Code', 'Robert Martin', 0);
                INSERT INTO books VALUES (99, 'Legacy title', 'Legacy author', 1);
                INSERT INTO loans VALUES
                    (10, 'S1', 1, '2026-11-01T10:00:00', '2026-11-15T10:00:00', 0),
                    (11, 'S2', 99, '2026-11-01T10:00:00', '2026-11-15T10:00:00', 1);
            """)
        db = self.open_database()
        columns = [row[1] for row in db.execute("PRAGMA table_info(books)")]
        self.assertEqual(columns, ["id", "title", "author", "total_copies"])
        self.assertEqual(
            db.execute("SELECT id, title, author, total_copies FROM books WHERE id = 99").fetchone(),
            (99, "Legacy title", "Legacy author", 1),
        )
        self.assertEqual(
            db.execute("SELECT id, member_id, book_id, borrow_date, due_date, returned "
                       "FROM loans ORDER BY id").fetchall(),
            [
                (10, "S1", 1, "2026-11-01T10:00:00", "2026-11-15T10:00:00", 0),
                (11, "S2", 99, "2026-11-01T10:00:00", "2026-11-15T10:00:00", 1),
            ],
        )
        self.assertEqual(self.stock(db), 0)
        with db:
            db.execute("UPDATE books SET total_copies = 4 WHERE id = 1")
        self.assertEqual(self.stock(self.open_database()), 3)

    def test_only_one_concurrent_request_gets_the_last_copy(self):
        db = self.open_database()
        with db:
            db.execute("UPDATE books SET total_copies = 1 WHERE id = 1")
        start = Barrier(2)

        def checkout(member_id):
            with closing(sqlite3.connect(self.db_path)) as connection:
                start.wait(timeout=5)
                return Library.borrow(connection, member_id, 1)

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(checkout, ("S1", "S2"))), [False, True])
        self.assertEqual(self.stock(db), 0)

    def test_keeps_member_limit_loan_period_and_late_fine(self):
        db = self.open_database()
        for _ in range(3):
            self.assertTrue(Library.borrow(db, "S1", 1))
        self.assertFalse(Library.borrow(db, "S1", 2))
        self.assertIn("Borrowing limit reached", self.output.getvalue())
        first = db.execute("SELECT id, borrow_date, due_date FROM loans ORDER BY id").fetchone()
        self.assertEqual(datetime.fromisoformat(first[2]) - datetime.fromisoformat(first[1]),
                         timedelta(days=14))
        with db:
            db.execute("UPDATE loans SET due_date = ? WHERE id = ?",
                       ((datetime.now() - timedelta(days=2, hours=1)).isoformat(), first[0]))
        self.assertTrue(Library.return_book(db, "S1", 1))
        self.assertIn("Fine: 2", self.output.getvalue())

    def test_command_line_shows_stock_after_checkout_and_return(self):
        run = subprocess.run(
            [sys.executable, str(Path(Library.__file__).resolve())],
            cwd=self.work_dir,
            input="1\nClean Code\n2\nS1\n1\n1\nClean Code\n3\nS1\n1\n1\nClean Code\n4\n",
            text=True,
            capture_output=True,
            check=True,
            timeout=10,
        )
        stock_lines = [line for line in run.stdout.splitlines() if "Available copies:" in line]
        self.assertEqual([line.rsplit(":", 1)[1].strip() for line in stock_lines], ["3", "2", "3"])
