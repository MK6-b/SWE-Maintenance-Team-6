"""MR-02: Library.py depends on a repository, not on SQLite.

The same rules are run against the in-memory repository, with no database at all.
If these pass, swapping the database only needs a new LibraryRepository class.
"""
import ast
from datetime import timedelta
from pathlib import Path

import pytest

import Library as library
from repository import InMemoryLibraryRepository, LibraryRepository, SqliteLibraryRepository


@pytest.fixture
def repo(clock):
    store = InMemoryLibraryRepository()
    store.initialise(library.DEMO_MEMBERS, library.DEMO_BOOKS)
    return store


def test_sqlite_repository_implements_the_interface(db):
    assert isinstance(SqliteLibraryRepository(db), LibraryRepository)


def test_search_works_on_another_backend(repo):
    assert repo.search_books("martin") == [
        (1, "Clean Code", "Robert Martin", 3),
        (2, "Refactoring", "Martin Fowler", 1),
    ]


def test_borrow_and_return_without_a_database(repo, clock, capsys):
    assert library.borrow(repo, "S1", 1) is True
    assert repo.available_copies(1) == 2

    clock.advance(days=14 + 3, hours=1)
    assert library.return_book(repo, "S1", 1) is True
    assert "Fine: 3" in capsys.readouterr().out
    assert repo.available_copies(1) == 3


@pytest.mark.parametrize(
    "member_id, book_id, error",
    [("NOPE", 1, "Member not found"), ("S1", 99, "Book not found")],
)
def test_borrow_rules_on_another_backend(repo, capsys, member_id, book_id, error):
    assert library.borrow(repo, member_id, book_id) is False
    assert capsys.readouterr().out == error + "\n"


def test_last_copy_and_loan_limit_on_another_backend(repo, capsys):
    assert library.borrow(repo, "S1", 2)
    assert not library.borrow(repo, "S2", 2)
    assert library.borrow(repo, "S1", 1)
    assert library.borrow(repo, "S1", 1)
    assert not library.borrow(repo, "S1", 3)
    out = capsys.readouterr().out
    assert "Book is unavailable" in out
    assert "Borrowing limit reached" in out


def test_business_layer_contains_no_sql():
    """Library.py must not run SQL itself; every query goes through the repository."""
    tree = ast.parse(Path(library.__file__).read_text(encoding="utf-8"))
    calls = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert not calls & {"execute", "executemany", "executescript", "cursor"}
