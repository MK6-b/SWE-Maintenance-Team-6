# Phase 2 maintenance

- MR-01 adds multiple copies per title. Availability is calculated from `total_copies` and open loans. The migration preserves existing book IDs and loans.
- MR-02 is implemented. `repository.py` defines the `LibraryRepository` interface with two implementations: `SqliteLibraryRepository` (holds all the SQL) and `InMemoryLibraryRepository` (no database). `Library.py` no longer contains SQL, so the database can be replaced by adding a new implementation of the interface.
- Corrective maintenance handles non-numeric Book IDs during borrowing and returning and returns the user to the menu.

Run the tests from the repository root with `python -m pytest -q`. All 78 tests passed for this snapshot.
