# Code Smells: Legacy Library Management System (SWM-12)

Line numbers refer to `Library.py` as committed in the initial legacy baseline (`4b3ed33`).

## Function map

| Function        | Lines   | LOC | Responsibilities mixed together                                         |
|-----------------|---------|-----|---------------------------------------------------------------------------|
| `setup()`       | 4–58    | 55  | open connection, DDL for 3 tables, hard-coded seed data, 2 commits        |
| `search_books()`| 59–74   | 16  | SQL query, LIKE pattern building, console output, return rows             |
| `borrow()`      | 75–141  | 67  | 4 SQL reads, 5 business rules, date maths, 2 writes, commit, console output |
| `return_book()` | 142–180 | 39  | SQL read, fine calculation, 2 writes, commit, console output              |
| `main()`        | 181–211 | 31  | menu UI, input parsing, dispatch, connection lifecycle                     |

## Code smells

| #  | Smell | Lines | Evidence / why it hurts |
|----|-------|-------|-------------------------|
| 1  | **Long Method** | 75–141 | `borrow()` is 67 lines, about a third of the file, with 5 early-exit branches (cyclomatic complexity 6). The brief singles it out in Phase 3. |
| 2  | **Mixed responsibilities** (no layering) | 77–115, 85/89/100/104/114/139; 60–72; 144–178 | Each function does data access, business rules and UI (`print`) all at once. There are no Member, Book, Loan, repository or service units. |
| 3  | **Direct DB access / no data-access layer** → **Shotgun Surgery** | 7–55, 61–66, 77–80, 92–95, 107–111, 120–135, 144–148, 163–171 | Raw `sqlite3` SQL is inlined in every function, so MR-02 (replace the DB) means editing all 4 functions. |
| 4  | **Magic numbers** | 113 (`3`), 118 (`14`), 161 (fine = 1 per day, implicit), 103/133/169 (`0`/`1` availability), 109/123/164 (`0`/`1` returned) | Business rules (loan limit, loan period, fine rate) are hard-coded literals with no names. |
| 5  | **Magic strings** | 38, 42, 88 (`"ACTIVE"`); 192, 196, 201, 206 (`"1"`…`"4"`) | Member status and menu codes are bare literals, and the status comparison is case-sensitive. |
| 6  | **Primitive Obsession** | 71–72 (`row[0..3]`), 82/88 (`member[1]`), 97/103 (`book[0]`), 156–157 (`loan[0]`, `loan[1]`); 20, 31 (bool as INTEGER); 29–30 (dates as TEXT) | Entities are positional tuples. Changing a SELECT's column order silently breaks the code that reads it. |
| 7  | **Global variable / hard-coded configuration** | 3, 5 | `DB = "library.db"` is a module global read inside `setup()`. The DB location can't be injected. |
| 8  | **Seed/test data in production code** | 37–55 | The demo members and books are inserted on every start, inside the schema function. |
| 9  | **Duplicated code** | 37–55 (5 near-identical INSERTs); 65 (`"%"+text+"%"` twice); 132–135 vs 168–171 (`UPDATE books SET available=…`); 197–198 vs 202–203 (member/book input prompts); 35 & 57 (two commits); `c = db.cursor()` at 6, 60, 76, 143 | Copy-paste patterns. Any fix has to be applied in several places. |
| 10 | **Redundant / denormalised state** | 20 vs 31 | `books.available` duplicates what can be derived from `loans.returned`. The two can drift apart (see Q4, Q5 below). |
| 11 | **Design can't represent copies** (blocks MR-01) | 20, 103, 133, 169 | `available` is used as a 0/1 flag. One borrow sets it to 0 and one return sets it to 1, whatever the count was. |
| 12 | **Hidden dependency on system clock** | 117, 158 | `datetime.now()` is called directly, so due dates and fines can't be tested without patching the module. |
| 13 | **Lost result: computed value never returned or stored** | 160–161, 177–178 | The fine is only printed. `return_book()` returns `True` and the `loans` table has no fine column. |
| 14 | **Error signalling by print + `False`** | 85–86, 89–90, 100–101, 104–105, 114–115, 153–154 | Callers get `False` with no reason, and the reason exists only on stdout. |
| 15 | **Feature Envy** | 88, 103, 107–115 | `borrow()` evaluates member status, book availability and loan counts itself instead of asking Member, Book or Loan objects. |
| 16 | **Switch statement** | 192–211 | The menu is an `if/elif` chain, so every new feature means editing `main()`. |
| 17 | **Missing error handling** | 198, 203 | `int(input(...))` raises `ValueError` and crashes the program on non-numeric input. |
| 18 | **No transaction boundary / resource handling** | 120–137, 163–173, 5, 207 | Two writes are followed by one commit with no rollback on failure. The connection isn't managed with a context manager, and an exception skips `db.close()`. |
| 19 | **Missing referential integrity** | 27–28, 11 | `loans.member_id` and `loans.book_id` have no `REFERENCES`. `status` is free text with no `CHECK`. |
| 20 | **Unused data** | 78 | `SELECT id,status` fetches `id`, but `member[0]` is never used. |
| 21 | **Uncommunicative names** | 6, 60, 76, 143 (`c`), 160 (`late`) | `c` for cursor. `late` is a day count, not a boolean. |
| 22 | **No documentation, PEP 8 layout** | whole file; 58/59, 74/75, 141/142, 180/181, 211/212 | No docstrings and no blank lines between top-level definitions. |
| 23 | **Broken entry point** | 212 | `if name == "main":` should be `if __name__ == "__main__":`. `name` is undefined, so importing or running the file raises `NameError` and the program never starts. |

## Latent defects / quirks found while characterising

These are what the code does today. The characterization tests (SWM-13) pin them down on
purpose, so a refactoring can't change them by accident. Each one is a possible change request.

| #   | Behaviour | Lines | Test |
|-----|-----------|-------|------|
| Q1  | `%` and `_` in the search text are not escaped and act as wildcards (`"%"` returns every book). | 65 | `test_search_wildcards_are_not_escaped` |
| Q2  | Fine = whole days late, with the fraction truncated. Returning 23 h 59 m late costs nothing. | 160–161 | `test_return_partial_day_late_is_not_fined` |
| Q3  | Member status check is case-sensitive: `"active"` is rejected. | 88 | `test_borrow_rejects_lowercase_active_status` |
| Q4  | A book with `available = 2` is borrowable, then set to `0` (copies lost). | 103, 133 | `test_borrow_book_with_available_greater_than_one_sets_zero` |
| Q5  | Return always sets `available = 1`, even if it was 2 before. | 169 | `test_return_always_sets_available_to_one` |
| Q6  | Only `available == 0` blocks borrowing. Negative values count as available. | 103 | `test_borrow_negative_availability_is_treated_as_available` |
| Q7  | The limit check runs after the availability check, so the error message depends on check order. | 103–115 | `test_borrow_check_order_*` |
| Q8  | The fine isn't persisted anywhere. | 160–178 | `test_return_fine_is_not_persisted` |
| Q9  | Non-numeric book ID crashes the CLI. | 198, 203 | `test_main_non_numeric_book_id_crashes` |
| Q10 | Re-running `setup()` keeps existing state: seeds are `INSERT OR IGNORE` and don't reset availability. | 37–55 | `test_setup_is_idempotent_and_keeps_state` |
| Q11 | Importing the module raises `NameError` (smell 23). | 212 | `test_import_without_name_global_raises_nameerror` |
