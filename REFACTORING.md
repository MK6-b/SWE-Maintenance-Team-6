# Phase 3: Refactoring Log

The refactoring was applied to the maintained system (v03), which already contains MR-01, MR-02
and the Book ID fix. The three refactorings are part of the milestone commit
"04 - Refactor borrowing module" (tag `v04`). Smell numbers refer to [CODE_SMELLS.md](CODE_SMELLS.md).
Complexity figures are cyclomatic complexity (CC), counted per function.

| # | Jira   | Refactoring                                  | Smells addressed |
|---|--------|----------------------------------------------|------------------|
| 1 | SWM-24 | Extract Method on `borrow()`                 | #1 Long Method, #15 Feature Envy |
| 2 | SWM-25 | Replace Magic Number with Symbolic Constant  | #4 Magic numbers, #5 Magic strings |
| 3 | SWM-26 | Separate UI from business logic              | #2 Mixed responsibilities, #13 Lost result, #14 Error signalling by print, #12 Clock dependency |

**Safety net:** the full test suite (characterization tests plus the MR-01, MR-02 and Book ID
tests, 78 in total at v03) was run before and after every step, unchanged. The characterization
tests check return values, exact console output and database state.

---

## Refactoring 1: Extract Method on `borrow()`  (SWM-24)

| Item | Description |
|---|---|
| Code smell addressed | **Long Method** (#1): at v03 `borrow()` was 32 lines (38–69). One function opened the transaction, checked 5 business rules, worked out the due date, added the loan and printed the output. Also **Feature Envy** (#15). |
| Refactoring technique | **Extract Method** (Fowler). The rules became `check_borrow_rules()` (the 5 rules, same order) and the date maths became `calculate_due_date()`. The data lookups already live in the repository (MR-02). |
| Before | `borrow()` lines 38–69, 32 lines, CC 6 |
| After | `borrow()` lines 65–78, 14 lines, CC 2. Branching moved to `check_borrow_rules()` (lines 38–58, 21 lines, CC 6). `calculate_due_date()` is 2 lines, CC 1. |
| Behaviour preserved? | Yes. The rules are evaluated in the original order and the first failure's message is printed. The loan is added only on success, inside the same transaction. |
| Tests run / result | `pytest -q`: **78 passed** before, **78 passed** after. |

**Before** (v03, abridged):
```python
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
        ...                                   # 3 more checks, date maths, add_loan
    print("Book borrowed. Due:", due.date())
    return True
```

**After:**
```python
def borrow(db, member_id, book_id):
    repo = as_repository(db)
    with repo.transaction():
        error = check_borrow_rules(repo, member_id, book_id)
        if error:
            print(error)
            return False

        today = datetime.now()
        due = calculate_due_date(today)
        repo.add_loan(member_id, book_id, today, due)

    print("Book borrowed. Due:", due.date())
    return True
```

---

## Refactoring 2: Replace Magic Number with Symbolic Constant  (SWM-25)

| Item | Description |
|---|---|
| Code smell addressed | **Magic numbers** (#4): `3` (loan limit), `14` (loan period) and an implicit fine of 1 per day. **Magic strings** (#5): `"ACTIVE"` and the menu codes `"1"`–`"4"`. |
| Refactoring technique | **Replace Magic Number with Symbolic Constant** (Fowler). Module-level constants are grouped as business rules, stored codes and menu choices. The 0/1 loan flags were already named `LOAN_OPEN` / `LOAN_RETURNED` in `repository.py` (MR-02), and the 0/1 `available` flag no longer exists (MR-01). |
| Before | Literals at lines 46, 55, 62, 91, 111, 115, 124 and 129 (after Refactoring 1) |
| After | Constants at lines 9–20: `MAX_ACTIVE_LOANS = 3`, `LOAN_PERIOD_DAYS = 14`, `FINE_PER_DAY_LATE = 1`, `STATUS_ACTIVE`, `MENU_SEARCH/BORROW/RETURN/EXIT`. Each requirement is now one line to change. |
| Behaviour preserved? | Yes. Every constant holds the literal it replaced. `fine = late * FINE_PER_DAY_LATE` equals `late` while the rate is 1. |
| Tests run / result | `pytest -q`: **78 passed**. |
| Not changed | The demo rows in `DEMO_MEMBERS` / `DEMO_BOOKS` keep their literals. They are seed data (#8). |

**Before:**
```python
if repo.count_active_loans(member_id) >= 3:
...
return borrow_date + timedelta(days=14)
...
fine = late if late > 0 else 0
...
if choice == "1":
```

**After:**
```python
MAX_ACTIVE_LOANS = 3
LOAN_PERIOD_DAYS = 14
FINE_PER_DAY_LATE = 1
...
if repo.count_active_loans(member_id) >= MAX_ACTIVE_LOANS:
...
return borrow_date + timedelta(days=LOAN_PERIOD_DAYS)
...
fine = late * FINE_PER_DAY_LATE if late > 0 else 0
...
if choice == MENU_SEARCH:
```

---

## Refactoring 3: Separate UI from business logic  (SWM-26)

| Item | Description |
|---|---|
| Code smell addressed | **Mixed responsibilities** (#2): business rules and `print` were in the same functions. **Lost result** (#13): the fine was only printed. **Error signalling by print + False** (#14). **Hidden clock dependency** (#12). |
| Refactoring technique | **Separate Domain from Presentation** (Fowler), using **Extract Function** and **result objects** (`BorrowResult`, `ReturnResult`). The file now has two layers. |
| Before | `search_books()` 43–49, `borrow()` 79–92, `return_book()` 95–111 (17 lines, CC 4) and `main()` 114–148 (35 lines, CC 7) each mixed console I/O with logic. |
| After | **Business layer** (lines 48–128) never calls `print()` or `input()`. It contains `find_books()`, `check_borrow_rules()`, `calculate_due_date()`, `borrow_book() → BorrowResult`, `calculate_fine()` and `return_loan() → ReturnResult`. `borrow_book` and `return_loan` take an optional `now`.<br>**UI layer** (lines 131–212) keeps the old public names `search_books()`, `borrow()` and `return_book()` with the same return values and output, and adds `print_menu()` and `ask_member_and_book()`. `return_book()` is now 11 lines, CC 3. `main()` is now 26 lines. |
| Behaviour preserved? | Yes. The console output is identical, character for character. |
| Tests run / result | `pytest -q`: **78 existing tests passed, unchanged**. In addition, **13 new tests** (`tests/test_business_layer.py`) call the business layer directly and assert that it returns results and prints nothing. Total: **91 passed**. |

**Before:**
```python
def return_book(db, member_id, book_id):
    repo = as_repository(db)
    with repo.transaction():
        loan = repo.find_open_loan(member_id, book_id)
        if not loan:
            print("Active loan not found")
            return False
        late = (datetime.now() - loan.due_date).days
        fine = late * FINE_PER_DAY_LATE if late > 0 else 0
        repo.close_loan(loan.id)
    print("Book returned")
    if fine:
        print("Fine:", fine)
    return True
```

**After:**
```python
# Business layer
def return_loan(db, member_id, book_id, now=None):
    repo = as_repository(db)
    with repo.transaction():
        loan = repo.find_open_loan(member_id, book_id)
        if not loan:
            return ReturnResult(False, error="Active loan not found")
        fine = calculate_fine(loan.due_date, now or datetime.now())
        repo.close_loan(loan.id)
    return ReturnResult(True, fine=fine)

# UI layer
def return_book(db, member_id, book_id):
    result = return_loan(db, member_id, book_id)
    if not result.success:
        print(result.error)
        return False
    print("Book returned")
    if result.fine:
        print("Fine:", result.fine)
    return True
```

---

## Evidence of behaviour preservation

| Stage | Tests before the business-layer suite | Business-layer tests | Total |
|---|---|---|---|
| Maintained system (v03) | 78 passed | n/a | 78 |
| After Refactoring 1 | 78 passed | n/a | 78 |
| After Refactoring 2 | 78 passed | n/a | 78 |
| After Refactoring 3 (v04) | 78 passed | 13 passed | 91 |

## Metrics (Library.py)

| Metric | Maintained v03 | Refactored v04 |
|---|---|---|
| `borrow()` length / CC | 32 lines / 6 | 9 lines / 2 (UI) + `borrow_book()` 13 lines / 3 |
| Longest function (excluding `setup`) | `main()` 35 lines, `borrow()` 32 lines | `main()` 26 lines, `check_borrow_rules()` 21 lines |
| Highest CC | 7 (`main`) | 7 (`main`), 6 (`check_borrow_rules`) |
| Functions / classes | 6 / 0 | 14 / 2 |
| LOC | 129 | 216 |
| Functions doing console I/O (`print`/`input`) | 4 of 6 | 6 of 14 (UI layer only) |
| SQL calls in Library.py | 0 (moved to `repository.py` by MR-02) | 0 |

The line count grew because of named functions, docstrings, blank lines and the result
classes. The complexity that used to sit in `borrow()` is now spread across small,
single-purpose units.

## Already handled before refactoring

- The broken entry point `if name == "main":` (smell #23) was fixed in MR-01, and the
  non-numeric Book ID crash in the corrective fix (SWM-21).
- Raw SQL in each function (#3) was moved into `repository.py` by MR-02, and the `available`
  flag (#11) was replaced by `total_copies` in MR-01.
