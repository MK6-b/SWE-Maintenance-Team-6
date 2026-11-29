import sqlite3
from dataclasses import dataclass
from typing import Optional
from datetime import datetime, timedelta

from repository import LibraryRepository, SqliteLibraryRepository

DB = "library.db"

# --- Business rules (requirements 2, 4, 5) ---
MAX_ACTIVE_LOANS = 3
LOAN_PERIOD_DAYS = 14
FINE_PER_DAY_LATE = 1

# --- Stored codes ---
STATUS_ACTIVE = "ACTIVE"

# --- Menu choices ---
MENU_SEARCH = "1"
MENU_BORROW = "2"
MENU_RETURN = "3"
MENU_EXIT = "4"

# --- Demo data, kept out of the schema code (smell #8) ---
DEMO_MEMBERS = [("S1", "Ali", "ACTIVE"), ("S2", "Sara", "ACTIVE")]
DEMO_BOOKS = [
    (1, "Clean Code", "Robert Martin", 3),
    (2, "Refactoring", "Martin Fowler", 1),
    (3, "Design Patterns", "Gamma et al.", 1),
]


def setup():
    """Open the SQLite database, create/upgrade the schema and seed demo data."""
    db = sqlite3.connect(DB)
    SqliteLibraryRepository(db).initialise(DEMO_MEMBERS, DEMO_BOOKS)
    return db


def as_repository(store):
    """Accept a repository, or a raw sqlite3 connection for backward compatibility."""
    if isinstance(store, LibraryRepository):
        return store
    return SqliteLibraryRepository(store)


# ======================================================================
# Business logic layer: no print(), input() or SQL below this point
# ======================================================================

@dataclass
class BorrowResult:
    success: bool
    error: Optional[str] = None
    due_date: Optional[datetime] = None


@dataclass
class ReturnResult:
    success: bool
    error: Optional[str] = None
    fine: int = 0


def find_books(db, text):
    return as_repository(db).search_books(text)


def check_borrow_rules(repo, member_id, book_id):
    """Return the reason the loan is refused, or None if it is allowed.

    Rules are checked in the original order; the first failure wins.
    """
    member = repo.find_member(member_id)
    if not member:
        return "Member not found"
    if member.status != STATUS_ACTIVE:
        return "Member is not active"

    copies = repo.available_copies(book_id)
    if copies is None:
        return "Book not found"
    if copies <= 0:
        return "Book is unavailable"

    if repo.count_active_loans(member_id) >= MAX_ACTIVE_LOANS:
        return "Borrowing limit reached"

    return None


def calculate_due_date(borrow_date):
    return borrow_date + timedelta(days=LOAN_PERIOD_DAYS)


def borrow_book(db, member_id, book_id, now=None):
    """Lend a book if all rules allow it. Returns a BorrowResult."""
    repo = as_repository(db)
    with repo.transaction():
        error = check_borrow_rules(repo, member_id, book_id)
        if error:
            return BorrowResult(False, error=error)

        today = now or datetime.now()
        due = calculate_due_date(today)
        repo.add_loan(member_id, book_id, today, due)

    return BorrowResult(True, due_date=due)


def calculate_fine(due_date, return_date):
    late = (return_date - due_date).days
    return late * FINE_PER_DAY_LATE if late > 0 else 0


def return_loan(db, member_id, book_id, now=None):
    """Close an open loan and work out the fine. Returns a ReturnResult."""
    repo = as_repository(db)
    with repo.transaction():
        loan = repo.find_open_loan(member_id, book_id)
        if not loan:
            return ReturnResult(False, error="Active loan not found")

        fine = calculate_fine(loan.due_date, now or datetime.now())
        repo.close_loan(loan.id)

    return ReturnResult(True, fine=fine)


# ===================================
# User interface layer: console input/output only, delegates to the above
# ======================================================================

def search_books(db, text):
    rows = find_books(db, text)

    for book_id, title, author, available in rows:
        print(book_id, title, "-", author, "Available copies:", available)

    return rows


def borrow(db, member_id, book_id):
    result = borrow_book(db, member_id, book_id)

    if not result.success:
        print(result.error)
        return False

    print("Book borrowed. Due:", result.due_date.date())
    return True


def return_book(db, member_id, book_id):
    result = return_loan(db, member_id, book_id)

    if not result.success:
        print(result.error)
        return False

    print("Book returned")
    if result.fine:
        print("Fine:", result.fine)
    return True


def print_menu():
    print("\nLIBRARY")
    print("1 Search")
    print("2 Borrow")
    print("3 Return")
    print("4 Exit")


def ask_member_and_book():
    """Return (member, book), or None if the Book ID is not a whole number."""
    member = input("Member ID: ")
    entered_id = input("Book ID: ")
    try:
        book = int(entered_id)
    except ValueError:
        print("Invalid Book ID. Enter a whole number.")
        return None
    return member, book


def main():
    db = setup()
    while True:
        print_menu()
        choice = input("Choice: ")

        if choice == MENU_SEARCH:
            text = input("Search: ")
            search_books(db, text)

        elif choice in (MENU_BORROW, MENU_RETURN):
            answer = ask_member_and_book()
            if answer is None:
                continue

            if choice == MENU_BORROW:
                borrow(db, *answer)
            else:
                return_book(db, *answer)

        elif choice == MENU_EXIT:
            db.close()
            break

        else:
            print("Invalid choice")


if __name__ == "__main__":
    main()