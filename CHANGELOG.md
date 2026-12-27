# Changelog

## 0.6.33-preview

First public source-only preview of the verified 0.6.33 engine. Earlier development history is not included in this source snapshot.

- Improved packed integer updates and associated page splitting; six UPDATE suites changed from 545/628 to 628/628 exact histories.
- Added matching results for 72 numeric and 60 tuple assignment histories; mutation-plan comparisons improved from 53/204 to 204/204.
- Primary overwrites improved from 72/192 to 192/192 histories; catalog-rename-split from 40/64 to 64/64.
- Delete-window improved from 53/120 to 104/120; sixteen histories still differ in database bytes. Prepared C-adapter recovery matched 60/60 histories.
- Source packaging documents limitations and includes original core, host, adapter, regression drivers and selected evidence. No binaries ship.
- Historical benchmarks: 569/573 faster, 507/573 at least 2×, with four losses. No universal performance claim.
