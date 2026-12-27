# Compatibility and reliability gaps

The external oracle is SQLite 3.55.0. The output and database file comparisons test finite sets only. The project is experimental.

- 188 of 192 observed function signatures; missing `edit` and `load_extension` at each of one and two arguments. A signature is not complete semantic parity.
- Delete-window: 104/120 histories and 328/360 steps exact. Remaining suffix deletions have different database bytes. Arbitrary page layouts, overflow, freelist reuse, autovacuum and dirty snapshots need broader tests.
- UPDATE/DELETE planning is not complete for nested queries, UPDATE FROM, arbitrary statistics, complex constraints or composite keys. Schema/alias binding does not generally handle recursive CTEs, correlated/ambiguous scopes, arbitrary virtual tables or custom collations.
- C adapter supports private in-memory databases and a subset of the public interface; application-defined functions, virtual tables and arbitrary prepare flags are incomplete.
- WAL, locking, multiwriter operation, arbitrary SQL/API combinations, fault recovery and full durability are not established. The shell can overwrite files, rollback does not undo external exports, and `-safe` is unsupported.
- Windows profiles had diagnostic newline differences, and native macOS/graphical runtime was not verified. Windows CLI point and startup comparisons included losses.
