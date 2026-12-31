# BloodLite 0.6.33 Preview

An independently developed SQL database engine written in Blood, with a native C command-line host and experimental in-memory C compatibility adapter. SQLite 3.55.0 is a separately supplied comparison oracle, not the implementation. This public source snapshot is the 0.6.33 Preview engine; it is **experimental, not a production-ready SQLite replacement**.

## Build and smoke-test (Linux)

Use an isolated environment with Blood 0.0.28, a compatible Clang/LLVM toolchain, and a C compiler/linker. Use only disposable databases and trusted SQL.

```sh
bash verify-source.sh
```

On 31 December 2026 this script passed all 177 tests with Blood 0.0.28 and Clang 21.1.8 on Linux x86-64. It builds the static engine and C host without profile-guided optimization, checks an in-memory query, then builds an independent Blood consumer and verifies its prepared statements and snapshot round trip.

For the release's profile-guided Linux build recipe, see `host/build-linux.sh` (Clang/LLVM 21, LLD and profile runtime, Python 3, C compiler, Zig 0.15.2). For the separate experimental C adapter, run `bash abi/build.sh build/compat`. The two headers are distinct; the adapter only supports a subset of the SQLite API and private memory databases.

The `app/src/` tree includes the original authored engine and its Blood tests. The `tests/` tree contains authored differential test drivers and synthetic fixtures, including saved digests/streams from the reference shell. Some test scripts require independently supplied SQLite 3.55.0 binaries or prior BloodLite releases, and some refer to historical report files not bundled here. They are retained for reproducibility, not a claim that the full historical release kit is self-contained. `verify.sh` documents the extensive historical six-argument test recipe. Do not run any differential suite against real data.

The Linux build uses the existing training SQL to collect a first-use profile in a fixed training environment. LLVM 21 orders the glibc executable from that profile. The release build checks that both execution paths were exercised and that the combined stack frames of main and the point reader fit in 8 KiB. Large-file point reads borrow the unused image span until the read-only probe finishes. The 24 KiB window limit and the full-snapshot fallback are unchanged. Release verification covers both Linux executables.

## Historical 0.6.33 evidence

- 177/177 Blood tests passed; the previously measured Linux executable independently answered the synthetic query `1|ok` in a publication review.
- 8,884 SELECT cases, 20,223 feature checks, 190/190 transaction cases and 576/576 row-width histories were reported by the historical release suite. The inventories overlap; these counts cannot be combined into a coverage percentage.
- 569/573 measured workload comparisons were faster than the pinned SQLite baseline; 507/573 met the 2× threshold. These are historical results from specific optimized binaries and host captures, not a new benchmark of this source-only snapshot.
- See [BENCHMARK.md](BENCHMARK.md), [GAPS.md](GAPS.md), and [CHANGELOG.md](CHANGELOG.md).

## Safety and scope

No full byte-for-byte, SQL, ABI, durability or all-platform compatibility claim is made. Do not use valuable data: the shell can overwrite regular files with mounted operations, rollback cannot undo external export writes, and safe mode is unsupported. Keep other database clients closed; locking, WAL and multiwriter semantics are incomplete. File replacement may lose ACLs and extended attributes. Native macOS runtime and production readiness remain unverified.

This release contains source and synthetic QA fixtures only. No compiler, SQLite engine, third-party corpus, executable, static library, WASM, historical kit, platform artwork/font assets, Studio package or production database is distributed. Platform binaries are not part of this source release.

See [LICENSE](LICENSE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
