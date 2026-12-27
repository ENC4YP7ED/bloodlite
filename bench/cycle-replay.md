# Replaying the same-connection transaction probe

Run from a disposable output directory under Linux. Pass absolute paths to the test-only SQLite headers and shared library and the two BloodLite adapter output directories. Both adapter directories must contain sqlite3.h and libbloodlite_compat.a.

```sh
taskset -c 10,11 bash /path/to/cycle-replay.sh /path/to/sqlite-headers /path/to/test-only.so /path/to/baseline /path/to/candidate
```

The runner compiles the same C file three times using the respective public headers. Only cycle-sqlite links the reference shared library. Output includes three executables and cycles.json. Use an available CPU set on the host.

One sample averages 40 fresh in-memory connections, each performing 128 transactions. Each connection prepares one INSERT before timing. Empty transactions execute BEGIN then COMMIT. The write workload also binds three integers and one short transient text parameter, steps the INSERT, resets the statement, and commits. Timing excludes connection setup, table creation, statement preparation, serialization and file writes. The aggregate statistic is the median across six samples, one per execution order, after a separate warmup. Each test checks the final serialized bytes from all 840 connection images, including warmup, against SQLite's first image. No claim follows about on-disk latency or concurrent writers.
