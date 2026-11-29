# Phase 4: Reuse and Domain Engineering

The university wants an Equipment Borrowing System. Lending equipment works like lending books. Someone borrows an item, returns it by a due date and may pay a fine. We compared the two systems to find what can be reused.

## Common features

| Feature | Library system | Equipment system |
|---|---|---|
| Borrower check | Only ACTIVE members can borrow | Only ACTIVE students or staff can borrow |
| Loan limit | Maximum open loans per member | Maximum open loans per borrower |
| Availability | Copies minus open loans (MR-01) | Units minus open loans |
| Due date | Borrow date + loan period | Borrow date + loan period |
| Late fine | Charged per day late | Charged per day late |
| Search | By title or author | By name or type |
| Data storage | Repository interface (MR-02) | Same repository interface |

## Variable features

| Variation point | Library system | Equipment system |
|---|---|---|
| Item details | Title, author | Name, type, serial number |
| Loan period | 14 days | Depends on type, e.g. 1 day for a camera |
| Loan limit | 3 books | 1 or 2 items, per type |
| Fine rate | 1 unit per day | Higher rate, plus a damage charge |
| Item tracking | Number of copies per title | Each unit tracked by serial number |
| Eligibility | Any active member | Lab instruments need training approval |
| Return check | None | Condition check for damage or missing parts |

## Feature model

![Feature model of the borrowing domain](feature-model.png)

## Proposed reusable domain architecture

![Reusable domain architecture](reusable-architecture.png)

The architecture builds on the layers from Refactoring 3 and the repository from MR-02.
The shared LoanService holds the borrow, return, rule and fine logic for a general Item. Each system configures its own LendingPolicy. The item details, user interface and equipment extras are system-specific.
