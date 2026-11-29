import sqlite3
from datetime import datetime, timedelta

from repository import LibraryRepository, SqliteLibraryRepository

DB = "library.db"

DEMO_MEMBERS = [("S1", "Ali", "ACTIVE"), ("S2", "Sara", "ACTIVE")]
DEMO_BOOKS = [
    (1, "Clean Code", "Robert Martin", 3),
    (2, "Refactoring", "Martin Fowler", 1),
    (3, "Design Patterns", "Gamma et al.", 1),
]


def setup():
    db = sqlite3.connect(DB)
    SqliteLibraryRepository(db).initialise(DEMO_MEMBERS, DEMO_BOOKS)
    return db


def as_repository(store):
    """Accept a repository, or a raw sqlite3 connection for backward compatibility."""
    if isinstance(store, LibraryRepository):
        return store
    return SqliteLibraryRepository(store)


def search_books(db, text):
    rows = as_repository(db).search_books(text)

    for book_id, title, author, available in rows:
        print(book_id, title, "-", author, "Available copies:", available)

    return rows


def borrow(db, member_id, book_id):
    repo = as_repository(db)
    with repo.transaction():
        member = repo.find_member(member_id)

        if not member:
            print("Member not found")
            return False

        if member.status != "ACTIVE":
            print("Member is not active")
            return False

        copies = repo.available_copies(book_id)
        if copies is None:
            print("Book not found")
            return False

        if copies <= 0:
            print("Book is unavailable")
            return False

        if repo.count_active_loans(member_id) >= 3:
            print("Borrowing limit reached")
            return False

        today = datetime.now()
        due = today + timedelta(days=14)
        repo.add_loan(member_id, book_id, today, due)

    print("Book borrowed. Due:", due.date())
    return True


def return_book(db, member_id, book_id):
    repo = as_repository(db)
    with repo.transaction():
        loan = repo.find_open_loan(member_id, book_id)

        if not loan:
            print("Active loan not found")
            return False

        late = (datetime.now() - loan.due_date).days
        fine = late if late > 0 else 0
        repo.close_loan(loan.id)

    print("Book returned")
    if fine:
        print("Fine:", fine)
    return True


def main():
    db = setup()
    while True:
        print("\nLIBRARY")
        print("1 Search")
        print("2 Borrow")
        print("3 Return")
        print("4 Exit")

        choice = input("Choice: ")

        if choice == "1":
            text = input("Search: ")
            search_books(db, text)

        elif choice in ("2", "3"):
            member = input("Member ID: ")
            entered_id = input("Book ID: ")
            try:
                book = int(entered_id)
            except ValueError:
                print("Invalid Book ID. Enter a whole number.")
                continue

            if choice == "2":
                borrow(db, member, book)
            else:
                return_book(db, member, book)

        elif choice == "4":
            db.close()
            break

        else:
            print("Invalid choice")


if __name__ == "__main__":
    main()
