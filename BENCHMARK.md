# Historical 0.6.33 Preview measurements

This table is derived from the retained release benchmark records, not newly measured source package performance. The comparator was optimized SQLite 3.55.0; the measured candidate executable and optimized timing clients are not distributed. The workload score was the lowest per-capture ratio of median SQLite time to median BloodLite time, before rounding. A win is strictly greater than 1; the target is at least 2 in every capture.

| Group | Comparisons | Faster | At least 2× |
| --- | ---: | ---: | ---: |
| Linux core | 190 | 190 | 139 |
| Linux warm aggregates | 360 | 360 | 360 |
| Windows portable CLI | 6 | 5 | 0 |
| Windows text CLI | 6 | 5 | 0 |
| Windows embedded | 9 | 9 | 8 |
| Windows startup | 2 | 0 | 0 |
| Total reported workload rows | 573 | 569 | 507 |

Rows include correlated workload variants. This is not a universal score or correctness metric. The warm aggregate tests exclude preparation and validate results and serialized database images. Separate 14 Linux range checks were faster but only one reached 2×, and are not added to the 573 rows. Full historical measurements available as sanitized prior-record data in `evidence/workloads.json`; `evidence/coverage.json` records overlapping compatibility observations. Historical release source/test pins and a lightweight publication smoke-check receipt are in `evidence/VERIFICATION.txt`.

Rebuild, then measure on the actual target system with pinned reference binaries and report all failures. Do not infer the optimized release's numbers from a non-PGO build.
