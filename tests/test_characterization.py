"""Characterization tests for the legacy Library Management System.

These tests pin down what the code does today, not what it should do. Tests marked
"QUIRK" lock in behaviour that is probably a defect (see CODE_SMELLS.md, Q1-Q11).
If a refactoring breaks one of them, observable behaviour changed. Only change such a
test on purpose, as part of a documented change request.
"""
import sqlite3
from datetime import datetime, timedelta

import pytest

import Library as library
from conftest import FIXED_NOW, add_book, add_member, availability, loans

DUE = FIXED_NOW + timedelta(days=14)  # 2026-11-15 10:00


# =====================================================================
# setup()  (lines 4-58)
# =====================================================================

class TestSetup:
    def test_creates_db_file_at_configured_path(self, db, db_path):
        assert db_path.exists()

    def test_schema(self, db):
        def cols(table):
            return [(r[1], r[2], r[5]) for r in db.execute(f"PRAGMA table_info({table})")]

        assert cols("members") == [("id", "TEXT", 1), ("name", "TEXT", 0), ("status", "TEXT", 0)]
        assert cols("books") == [
            ("id", "INTEGER", 1), ("title", "TEXT", 0),
            ("author", "TEXT", 0), ("available", "INTEGER", 0),
        ]
        assert cols("loans") == [
            ("id", "INTEGER", 1), ("member_id", "TEXT", 0), ("book_id", "INTEGER", 0),
            ("borrow_date", "TEXT", 0), ("due_date", "TEXT", 0), ("returned", "INTEGER", 0),
        ]

    def test_no_foreign_keys_declared(self, db):
        assert db.execute("PRAGMA foreign_key_list(loans)").fetchall() == []

    def test_seed_members(self, db):
        assert db.execute("SELECT * FROM members ORDER BY id").fetchall() == [
            ("S1", "Ali", "ACTIVE"),
            ("S2", "Sara", "ACTIVE"),
        ]

    def test_seed_books(self, db):
        assert db.execute("SELECT * FROM books ORDER BY id").fetchall() == [
            (1, "Clean Code", "Robert Martin", 1),
            (2, "Refactoring", "Martin Fowler", 1),
            (3, "Design Patterns", "Gamma et al.", 1),
        ]

    def test_no_loans_initially(self, db):
        assert loans(db) == []

    def test_setup_is_idempotent_and_keeps_state(self, db, capsys):
        """QUIRK Q10: re-running setup() neither duplicates seeds nor resets availability."""
        library.borrow(db, "S1", 1)
        second = library.setup()
        try:
            assert second.execute("SELECT COUNT(*) FROM members").fetchone()[0] == 2
            assert second.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 3
            assert availability(second, 1) == 0
            assert len(loans(second)) == 1
        finally:
            second.close()

    def test_returns_open_connection(self, db):
        assert isinstance(db, sqlite3.Connection)


# =====================================================================
# search_books()  (lines 59-74)
# =====================================================================

class TestSearch:
    def test_match_on_title_case_insensitive(self, db, capsys):
        rows = library.search_books(db, "clean")
        assert rows == [(1, "Clean Code", "Robert Martin", 1)]
        assert capsys.readouterr().out == "1 Clean Code - Robert Martin Available: True\n"

    def test_match_on_author(self, db, capsys):
        rows = library.search_books(db, "Martin")
        assert rows == [
            (1, "Clean Code", "Robert Martin", 1),
            (2, "Refactoring", "Martin Fowler", 1),
        ]
        assert capsys.readouterr().out == (
            "1 Clean Code - Robert Martin Available: True\n"
            "2 Refactoring - Martin Fowler Available: True\n"
        )

    def test_partial_substring(self, db):
        assert [r[0] for r in library.search_books(db, "atter")] == [3]

    def test_empty_text_returns_all(self, db):
        assert [r[0] for r in library.search_books(db, "")] == [1, 2, 3]

    def test_no_match_returns_empty_and_prints_nothing(self, db, capsys):
        assert library.search_books(db, "zzz") == []
        assert capsys.readouterr().out == ""

    def test_shows_unavailable_after_borrow(self, db, capsys):
        library.borrow(db, "S1", 1)
        capsys.readouterr()
        rows = library.search_books(db, "Clean")
        assert rows == [(1, "Clean Code", "Robert Martin", 0)]
        assert capsys.readouterr().out == "1 Clean Code - Robert Martin Available: False\n"

    @pytest.mark.parametrize("text", ["%", "_"])
    def test_search_wildcards_are_not_escaped(self, db, text):
        """QUIRK Q1: user input is used as a raw LIKE pattern."""
        assert [r[0] for r in library.search_books(db, text)] == [1, 2, 3]

    def test_returns_list_of_tuples(self, db):
        rows = library.search_books(db, "Code")
        assert isinstance(rows, list) and isinstance(rows[0], tuple)


# =====================================================================
# borrow()  (lines 75-141)
# =====================================================================

class TestBorrowSuccess:
    def test_returns_true_and_prints_due_date(self, db, capsys):
        assert library.borrow(db, "S1", 1) is True
        assert capsys.readouterr().out == "Book borrowed. Due: 2026-11-15\n"

    def test_creates_loan_with_14_day_period(self, db):
        library.borrow(db, "S1", 1)
        assert loans(db) == [("S1", 1, FIXED_NOW.isoformat(), DUE.isoformat(), 0)]

    def test_dates_stored_as_iso_text(self, db):
        library.borrow(db, "S1", 1)
        borrow_date, due_date = db.execute("SELECT borrow_date, due_date FROM loans").fetchone()
        assert borrow_date == "2026-11-01T10:00:00"
        assert due_date == "2026-11-15T10:00:00"

    def test_marks_book_unavailable(self, db):
        library.borrow(db, "S1", 1)
        assert availability(db, 1) == 0
        assert availability(db, 2) == 1

    def test_changes_are_committed(self, db, db_path):
        library.borrow(db, "S1", 1)
        other = sqlite3.connect(db_path)
        try:
            assert len(loans(other)) == 1
            assert availability(other, 1) == 0
        finally:
            other.close()

    def test_can_borrow_up_to_three(self, db):
        assert [library.borrow(db, "S1", b) for b in (1, 2, 3)] == [True, True, True]


class TestBorrowRejections:
    def test_unknown_member(self, db, capsys):
        assert library.borrow(db, "NOPE", 1) is False
        assert capsys.readouterr().out == "Member not found\n"
        assert loans(db) == [] and availability(db, 1) == 1

    def test_member_id_is_case_sensitive(self, db, capsys):
        assert library.borrow(db, "s1", 1) is False
        assert capsys.readouterr().out == "Member not found\n"

    @pytest.mark.parametrize("status", ["SUSPENDED", "INACTIVE", "", None])
    def test_inactive_member(self, db, capsys, status):
        add_member(db, "S9", status=status)
        assert library.borrow(db, "S9", 1) is False
        assert capsys.readouterr().out == "Member is not active\n"
        assert loans(db) == []

    def test_borrow_rejects_lowercase_active_status(self, db, capsys):
        """QUIRK Q3: status comparison is case-sensitive."""
        add_member(db, "S9", status="active")
        assert library.borrow(db, "S9", 1) is False
        assert capsys.readouterr().out == "Member is not active\n"

    def test_unknown_book(self, db, capsys):
        assert library.borrow(db, "S1", 99) is False
        assert capsys.readouterr().out == "Book not found\n"
        assert loans(db) == []

    def test_book_already_borrowed_by_someone_else(self, db, capsys):
        library.borrow(db, "S1", 1)
        capsys.readouterr()
        assert library.borrow(db, "S2", 1) is False
        assert capsys.readouterr().out == "Book is unavailable\n"
        assert len(loans(db)) == 1

    def test_same_member_cannot_borrow_same_book_twice(self, db, capsys):
        library.borrow(db, "S1", 1)
        capsys.readouterr()
        assert library.borrow(db, "S1", 1) is False
        assert capsys.readouterr().out == "Book is unavailable\n"

    def test_fourth_loan_hits_limit(self, db, capsys):
        add_book(db, 4)
        for b in (1, 2, 3):
            library.borrow(db, "S1", b)
        capsys.readouterr()
        assert library.borrow(db, "S1", 4) is False
        assert capsys.readouterr().out == "Borrowing limit reached\n"
        assert availability(db, 4) == 1
        assert len(loans(db)) == 3

    def test_limit_is_per_member(self, db):
        add_book(db, 4)
        for b in (1, 2, 3):
            library.borrow(db, "S1", b)
        assert library.borrow(db, "S2", 4) is True

    def test_limit_counts_only_unreturned_loans(self, db, capsys):
        add_book(db, 4)
        for b in (1, 2, 3):
            library.borrow(db, "S1", b)
        library.return_book(db, "S1", 2)
        assert library.borrow(db, "S1", 4) is True

    def test_limit_ignores_due_dates_and_overdue_loans(self, db, clock):
        add_book(db, 4)
        library.borrow(db, "S1", 1)
        clock.advance(days=30)  # loan 1 is now overdue
        assert library.borrow(db, "S1", 4) is True


class TestBorrowCheckOrder:
    """QUIRK Q7: checks run in a fixed order; the first failing one wins."""

    def test_borrow_check_order_member_before_book(self, db, capsys):
        assert library.borrow(db, "NOPE", 99) is False
        assert capsys.readouterr().out == "Member not found\n"

    def test_borrow_check_order_status_before_book(self, db, capsys):
        add_member(db, "S9", status="SUSPENDED")
        assert library.borrow(db, "S9", 99) is False
        assert capsys.readouterr().out == "Member is not active\n"

    def test_borrow_check_order_availability_before_limit(self, db, capsys):
        add_book(db, 4)
        add_book(db, 5)
        for b in (1, 2, 3):
            library.borrow(db, "S1", b)
        library.borrow(db, "S2", 4)
        capsys.readouterr()
        assert library.borrow(db, "S1", 4) is False
        assert capsys.readouterr().out == "Book is unavailable\n"


class TestBorrowAvailabilityQuirks:
    def test_borrow_book_with_available_greater_than_one_sets_zero(self, db):
        """QUIRK Q4: 'available' is a flag, not a count. 2 copies become 0 after one borrow."""
        add_book(db, 4, available=2)
        assert library.borrow(db, "S1", 4) is True
        assert availability(db, 4) == 0
        assert library.borrow(db, "S2", 4) is False

    def test_borrow_negative_availability_is_treated_as_available(self, db):
        """QUIRK Q6: only exactly 0 blocks a borrow."""
        add_book(db, 4, available=-1)
        assert library.borrow(db, "S1", 4) is True
        assert availability(db, 4) == 0


# =====================================================================
# return_book()  (lines 142-180)
# =====================================================================

class TestReturn:
    def test_no_active_loan(self, db, capsys):
        assert library.return_book(db, "S1", 1) is False
        assert capsys.readouterr().out == "Active loan not found\n"

    def test_on_time_return(self, db, clock, capsys):
        library.borrow(db, "S1", 1)
        clock.advance(days=3)
        capsys.readouterr()
        assert library.return_book(db, "S1", 1) is True
        assert capsys.readouterr().out == "Book returned\n"
        assert loans(db)[0][4] == 1
        assert availability(db, 1) == 1

    def test_return_exactly_at_due_time_no_fine(self, db, clock, capsys):
        library.borrow(db, "S1", 1)
        clock.set(DUE)
        capsys.readouterr()
        library.return_book(db, "S1", 1)
        assert capsys.readouterr().out == "Book returned\n"

    def test_return_partial_day_late_is_not_fined(self, db, clock, capsys):
        """QUIRK Q2: timedelta.days truncates, so 23h59m late is 0 days late."""
        library.borrow(db, "S1", 1)
        clock.set(DUE + timedelta(hours=23, minutes=59))
        capsys.readouterr()
        library.return_book(db, "S1", 1)
        assert capsys.readouterr().out == "Book returned\n"

    @pytest.mark.parametrize(
        "late_by, fine",
        [
            (timedelta(days=1), 1),
            (timedelta(days=1, hours=12), 1),
            (timedelta(days=10, hours=5), 10),
            (timedelta(days=100), 100),
        ],
    )
    def test_fine_is_one_unit_per_full_day_late(self, db, clock, capsys, late_by, fine):
        library.borrow(db, "S1", 1)
        clock.set(DUE + late_by)
        capsys.readouterr()
        assert library.return_book(db, "S1", 1) is True
        assert capsys.readouterr().out == f"Book returned\nFine: {fine}\n"

    def test_return_fine_is_not_persisted(self, db, clock):
        """QUIRK Q8: the fine exists only on stdout. Return value and DB don't record it."""
        library.borrow(db, "S1", 1)
        clock.set(DUE + timedelta(days=5))
        assert library.return_book(db, "S1", 1) is True
        row = db.execute("SELECT * FROM loans").fetchone()
        assert len(row) == 6  # no fine column
        assert row[5] == 1

    def test_wrong_member_cannot_return(self, db, capsys):
        library.borrow(db, "S1", 1)
        capsys.readouterr()
        assert library.return_book(db, "S2", 1) is False
        assert capsys.readouterr().out == "Active loan not found\n"
        assert availability(db, 1) == 0
        assert loans(db)[0][4] == 0

    def test_double_return(self, db, capsys):
        library.borrow(db, "S1", 1)
        library.return_book(db, "S1", 1)
        capsys.readouterr()
        assert library.return_book(db, "S1", 1) is False
        assert capsys.readouterr().out == "Active loan not found\n"

    def test_return_only_closes_matching_loan(self, db):
        library.borrow(db, "S1", 1)
        library.borrow(db, "S1", 2)
        library.return_book(db, "S1", 1)
        assert [(l[1], l[4]) for l in loans(db)] == [(1, 1), (2, 0)]
        assert availability(db, 1) == 1 and availability(db, 2) == 0

    def test_book_can_be_reborrowed_after_return(self, db):
        library.borrow(db, "S1", 1)
        library.return_book(db, "S1", 1)
        assert library.borrow(db, "S2", 1) is True
        assert [(l[0], l[4]) for l in loans(db)] == [("S1", 1), ("S2", 0)]

    def test_return_always_sets_available_to_one(self, db):
        """QUIRK Q5: return overwrites availability with 1, whatever it was."""
        add_book(db, 4, available=2)
        library.borrow(db, "S1", 4)
        library.return_book(db, "S1", 4)
        assert availability(db, 4) == 1

    def test_return_works_for_now_inactive_member(self, db):
        add_member(db, "S9")
        library.borrow(db, "S9", 1)
        db.execute("UPDATE members SET status='SUSPENDED' WHERE id='S9'")
        db.commit()
        assert library.return_book(db, "S9", 1) is True


# =====================================================================
# main()  (lines 181-211)
# =====================================================================

MENU = "\nLIBRARY\n1 Search\n2 Borrow\n3 Return\n4 Exit\n"


@pytest.fixture
def run_main(db_path, clock, monkeypatch, capsys):
    """Run main() with scripted input; return (stdout, connection used)."""

    def _run(*answers):
        feed = iter(answers)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(feed))
        captured = {}
        real_setup = library.setup

        def spy_setup():
            captured["db"] = real_setup()
            return captured["db"]

        monkeypatch.setattr(library, "setup", spy_setup)
        library.main()
        return capsys.readouterr().out, captured["db"]

    return _run


class TestMain:
    def test_exit_immediately(self, run_main):
        out, _ = run_main("4")
        assert out == MENU

    def test_exit_closes_connection(self, run_main):
        _, conn = run_main("4")
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_invalid_choice(self, run_main):
        out, _ = run_main("9", "4")
        assert out == MENU + "Invalid choice\n" + MENU

    def test_search_flow(self, run_main):
        out, _ = run_main("1", "Refactor", "4")
        assert out == MENU + "2 Refactoring - Martin Fowler Available: True\n" + MENU

    def test_borrow_then_return_flow(self, run_main, db_path):
        out, _ = run_main("2", "S1", "1", "3", "S1", "1", "4")
        assert out == (
            MENU + "Book borrowed. Due: 2026-11-15\n"
            + MENU + "Book returned\n"
            + MENU
        )
        check = sqlite3.connect(db_path)
        try:
            assert availability(check, 1) == 1
            assert loans(check)[0][4] == 1
        finally:
            check.close()

    def test_borrow_failure_flow(self, run_main):
        out, _ = run_main("2", "X", "1", "4")
        assert out == MENU + "Member not found\n" + MENU

    def test_book_id_with_whitespace_is_accepted(self, run_main):
        out, _ = run_main("2", "S1", " 2 ", "4")
        assert "Book borrowed." in out

    def test_choice_is_not_trimmed(self, run_main):
        out, _ = run_main(" 4", "4")
        assert out == MENU + "Invalid choice\n" + MENU

    @pytest.mark.parametrize("choice", ["2", "3"])
    def test_main_non_numeric_book_id_crashes(self, run_main, choice):
        """QUIRK Q9: int(input()) is unguarded; the CLI dies with ValueError."""
        with pytest.raises(ValueError):
            run_main(choice, "S1", "abc")


def test_import_does_not_start_cli():
    """With the conftest shim, importing doesn't enter the interactive loop."""
    assert callable(library.main)


def test_import_without_name_global_raises_nameerror():
    """QUIRK Q11: line 212 uses `name` instead of `__name__`, so a plain import fails."""
    import subprocess
    import sys
    from pathlib import Path

    repo = Path(library.__file__).resolve().parent
    result = subprocess.run(
        [sys.executable, "-c", "import Library"],
        cwd=repo, capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "NameError: name 'name' is not defined" in result.stderr
