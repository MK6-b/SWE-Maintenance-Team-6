import sqlite3
from datetime import datetime, timedelta

DB = "library.db"

CREATE_BOOKS_TABLE = """
    CREATE TABLE IF NOT EXISTS books(
        id INTEGER PRIMARY KEY,
        title TEXT,
        author TEXT,
        total_copies INTEGER NOT NULL DEFAULT 1 CHECK (total_copies >= 1)
    )
"""

AVAILABLE_COPIES_SQL = """
    b.total_copies - (
        SELECT COUNT(*) FROM loans
        WHERE book_id = b.id AND returned = 0
    )
"""


def migrate_books(db):
    columns = db.execute("PRAGMA table_info(books)")
    if not any(column[1] == "available" for column in columns):
        return

    db.execute("ALTER TABLE books RENAME TO books_legacy")
    db.execute(CREATE_BOOKS_TABLE)
    db.execute("""
        INSERT INTO books (id, title, author, total_copies)
        SELECT id, title, author, 1 FROM books_legacy
    """)
    db.execute("DROP TABLE books_legacy")


def setup():
    db = sqlite3.connect(DB)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS members(
                id TEXT PRIMARY KEY,
                name TEXT,
                status TEXT
            )
        """)
        db.execute(CREATE_BOOKS_TABLE)
        db.execute("""
            CREATE TABLE IF NOT EXISTS loans(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id TEXT,
                book_id INTEGER,
                borrow_date TEXT,
                due_date TEXT,
                returned INTEGER
            )
        """)
        migrate_books(db)

        db.executemany(
            "INSERT OR IGNORE INTO members (id, name, status) VALUES (?, ?, ?)",
            [("S1", "Ali", "ACTIVE"), ("S2", "Sara", "ACTIVE")],
        )
        db.executemany(
            """INSERT OR IGNORE INTO books (id, title, author, total_copies)
               VALUES (?, ?, ?, ?)""",
            [
                (1, "Clean Code", "Robert Martin", 3),
                (2, "Refactoring", "Martin Fowler", 1),
                (3, "Design Patterns", "Gamma et al.", 1),
            ],
        )
    return db


def search_books(db, text):
    pattern = "%" + text + "%"
    rows = db.execute(
        f"""SELECT b.id, b.title, b.author, {AVAILABLE_COPIES_SQL} AS available_copies
            FROM books AS b
            WHERE b.title LIKE ? OR b.author LIKE ?""",
        (pattern, pattern),
    ).fetchall()

    for book_id, title, author, available in rows:
        print(book_id, title, "-", author, "Available copies:", available)

    return rows


def borrow(db, member_id, book_id):
    with db:
        # Lock writes before checking stock so two checkouts cannot take the last copy.
        db.execute("BEGIN IMMEDIATE")
        member = db.execute(
            "SELECT id, status FROM members WHERE id = ?", (member_id,)
        ).fetchone()

        if not member:
            print("Member not found")
            return False

        if member[1] != "ACTIVE":
            print("Member is not active")
            return False

        book = db.execute(
            f"SELECT {AVAILABLE_COPIES_SQL} FROM books AS b WHERE b.id = ?",
            (book_id,),
        ).fetchone()
        if not book:
            print("Book not found")
            return False

        if book[0] <= 0:
            print("Book is unavailable")
            return False

        active_loans = db.execute(
            "SELECT COUNT(*) FROM loans WHERE member_id = ? AND returned = 0",
            (member_id,),
        ).fetchone()[0]
        if active_loans >= 3:
            print("Borrowing limit reached")
            return False

        today = datetime.now()
        due = today + timedelta(days=14)
        db.execute(
            """INSERT INTO loans (member_id, book_id, borrow_date, due_date, returned)
               VALUES (?, ?, ?, ?, 0)""",
            (member_id, book_id, today.isoformat(), due.isoformat()),
        )

    print("Book borrowed. Due:", due.date())
    return True


def return_book(db, member_id, book_id):
    with db:
        db.execute("BEGIN IMMEDIATE")
        loan = db.execute(
            """SELECT id, due_date FROM loans
               WHERE member_id = ? AND book_id = ? AND returned = 0
               ORDER BY id LIMIT 1""",
            (member_id, book_id),
        ).fetchone()

        if not loan:
            print("Active loan not found")
            return False

        loan_id, due_date = loan
        due = datetime.fromisoformat(due_date)
        late = (datetime.now() - due).days
        fine = late if late > 0 else 0
        db.execute("UPDATE loans SET returned = 1 WHERE id = ?", (loan_id,))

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

        elif choice == "2":
            member = input("Member ID: ")
            book = int(input("Book ID: "))
            borrow(db, member, book)

        elif choice == "3":
            member = input("Member ID: ")
            book = int(input("Book ID: "))
            return_book(db, member, book)

        elif choice == "4":
            db.close()
            break

        else:
            print("Invalid choice")


if __name__ == "__main__":
    main()
