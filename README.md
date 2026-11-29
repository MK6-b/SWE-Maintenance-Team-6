# Legacy Library Management System: Maintenance and Reengineering

SE431 Software Maintenance and Evolution, Fall 2026, Team 6.

This repository contains a small Python/SQLite library system (search, borrow and return books)
and its evolution from the original legacy code to a reengineered version. Each project milestone
is a commit with a version tag, so the history shows every stage of the work.

## Team

| Member | Student ID |
|---|---|
| Mohammed Kaylani | 4420205 |
| Abdulrahman Mahwmd | 4411085 |
| Abdulrahman Belal | 4320178 |
| Ahmad Hakimi | 4320010 |

## Requirements

- Python 3 (tested with Python 3.13; the program uses only the standard library)
- pytest, to run the tests

## How to run

```
python Library.py
```

The program creates `library.db` (SQLite) in the current folder on first run, with demo members
`S1` and `S2` and three demo books. Menu: 1 Search, 2 Borrow, 3 Return, 4 Exit.

## How to test

```
python -m pip install pytest
python -m pytest -q
```

Expected result: **91 passed**.

| Test file | What it checks |
|---|---|
| `tests/test_characterization.py` | The behaviour of the system as found in the legacy code (console output, rules, database state) |
| `tests/test_mr01.py` | MR-01: multiple copies per book, migration, last-copy locking |
| `tests/test_mr02.py` | MR-02: the repository interface and a second backend with no database |
| `tests/test_book_id.py` | Corrective fix: a non-numeric Book ID no longer crashes the program |
| `tests/test_business_layer.py` | Refactoring 3: the business layer returns results and prints nothing |

## Project structure

| Path | Contents |
|---|---|
| `Library.py` | Business logic layer and console user interface |
| `repository.py` | `LibraryRepository` interface with `SqliteLibraryRepository` and `InMemoryLibraryRepository` (all SQL lives here) |
| `tests/` | pytest test suite |
| `docs/` | Phase 4 reuse analysis: common and variable features, feature model, reusable domain architecture |
| `CODE_SMELLS.md` | The 23 code smells found in the legacy code, with line numbers |
| `MAINTENANCE.md` | Phase 2: MR-01, MR-02 and the corrective fix |
| `REFACTORING.md` | Phase 3: the three refactorings, before and after |

## Version history

| Tag | Milestone |
|---|---|
| `v01` | 01 - Initial legacy system |
| `v02` | 02 - Program comprehension analysis (code smells, characterization tests) |
| `v03` | 03 - Maintenance Request incorporation (MR-01, MR-02, Book ID fix) |
| `v04` | 04 - Refactor borrowing module (Extract Method, constants, UI/business separation) |
| `v05` | 05 - Equipment Borrowing System analysis for re-use |
| `v06` | 06 - Final reengineered system |

All work is committed to the `main` branch in milestone order. Commit messages carry the
Jira/Trello task keys (SWM-xx) of the work they contain.

## Use of AI tools

This project used Claude (Anthropic), It was used for:

- planning and support.

- moving the task list from Jira to Trello

- resolving a merge conflict between the MR-01 branch and the refactored code.

- Reviewing of the report and full project

All AI-assisted code was reviewed and tested by the team. The full test suite passes on every
milestone.
