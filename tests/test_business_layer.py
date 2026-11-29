"""Tests for the business-logic layer introduced by Refactoring 3.

These call the new functions directly. They check that the functions return
results instead of printing, and that they can be driven with an explicit
`now` instead of the system clock.
"""
from datetime import datetime, timedelta

import pytest

from conftest import FIXED_NOW, add_book, add_member, availability
import Library as library


def test_find_books_returns_rows_silently(db, capsys):
    assert [r[0] for r in library.find_books(db, "Martin")] == [1, 2]
    assert capsys.readouterr().out == ""


def test_borrow_book_success_result(db, capsys):
    result = library.borrow_book(db, "S1", 1)
    assert result == library.BorrowResult(True, due_date=FIXED_NOW + timedelta(days=14))
    assert availability(db, 1) == 2
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "member_id, book_id, error",
    [
        ("NOPE", 1, "Member not found"),
        ("S9", 1, "Member is not active"),
        ("S1", 99, "Book not found"),
    ],
)
def test_borrow_book_failure_result(db, capsys, member_id, book_id, error):
    add_member(db, "S9", status="SUSPENDED")
    result = library.borrow_book(db, member_id, book_id)
    assert result == library.BorrowResult(False, error=error)
    assert capsys.readouterr().out == ""


def test_borrow_book_accepts_explicit_now(db):
    when = datetime(2027, 1, 10, 9, 0)
    result = library.borrow_book(db, "S1", 1, now=when)
    assert result.due_date == when + timedelta(days=library.LOAN_PERIOD_DAYS)


def test_limit_uses_constant(db):
    for book_id in range(4, 4 + library.MAX_ACTIVE_LOANS):
        add_book(db, book_id)
        assert library.borrow_book(db, "S1", book_id).success
    assert library.borrow_book(db, "S1", 1).error == "Borrowing limit reached"


def test_return_loan_reports_fine_without_printing(db, capsys):
    library.borrow_book(db, "S1", 1)
    due = FIXED_NOW + timedelta(days=library.LOAN_PERIOD_DAYS)
    result = library.return_loan(db, "S1", 1, now=due + timedelta(days=3, hours=2))
    assert result == library.ReturnResult(True, fine=3 * library.FINE_PER_DAY_LATE)
    assert availability(db, 1) == 3
    assert capsys.readouterr().out == ""


def test_return_loan_without_open_loan(db):
    assert library.return_loan(db, "S1", 1) == library.ReturnResult(
        False, error="Active loan not found"
    )


@pytest.mark.parametrize(
    "late_by, fine",
    [(timedelta(0), 0), (timedelta(hours=23), 0), (timedelta(days=1), 1), (timedelta(days=-2), 0)],
)
def test_calculate_fine(late_by, fine):
    due = datetime(2026, 11, 15, 10, 0)
    assert library.calculate_fine(due, due + late_by) == fine