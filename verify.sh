#!/usr/bin/env bash
# Run in a writable copy with the Blood 0.0.28 compiler in PATH.
set -euo pipefail
if [ "$#" != 6 ]; then
    echo "Usage: bash verify.sh SQLITE_CLI SQLITE_O3_CLI SQLITE_HEADERS SQLITE_O3_SHARED_LIBRARY BLOODLITE_068_DIR BLOODLITE_0632_COMPAT_DIR" >&2
    exit 2
fi
ref=$(realpath "$1")
opt=$(realpath "$2")
inc=$(realpath "$3")
so=$(realpath "$4")
stable=$(realpath "$5")
previous=$(realpath "$6")
export TZ=UTC LC_ALL=C
cd "$(dirname "$0")"
out=$(mktemp -d "$PWD/trial.XXXXXXXX")
echo "Writing fresh results to $out"
(cd app && blood check && blood test && blood build bloodlite --release --opt 3 --emit staticlib -o "$out/libbloodlite.a")
bash host/build-linux.sh "$out"
bash abi/build.sh "$out"
python3 tests/cmd_order.py "$ref" "$out/bloodlite" "$out/cmd-order.json"
python3 tests/sparse_projection.py "$ref" "$out/bloodlite" "$out/sparse-projection.json"
python3 tests/interleaved_handles.py "$ref" "$inc" "$so" "$out" --report "$out/interleaved.json"
for name in repeat_point literal_projection point_series ordered_batch mixed_restart mixed_sizes mixed_text update_predicate update_history rollback_ranges delete_predicate append_splits; do
    python3 tests/"$name".py "$ref" "$out/bloodlite" "$out/$name.json"
done
python3 tests/alter_edges.py "$ref" "$out/bloodlite" --report "$out/alter_edges.json"
python3 tests/shell_catalog.py "$ref" "$out/bloodlite" --stress --report "$out/shell_catalog.json"
python3 tests/sequence_catalog.py "$ref" "$out/bloodlite" --report "$out/sequence_catalog.json"
python3 tests/exec_literal.py "$inc" "$so" "$out"
root="$PWD"
(cd "$out" && python3 "$root/tests/foreign_tx.py" "$ref" "$out/bloodlite" && python3 "$root/tests/schema_pragmas.py" "$ref" "$out/bloodlite")
(cd "$out" && python3 "$root/tests/pragma_interfaces.py" "$ref" "$out/bloodlite")
python3 tests/diskused_probe.py "$ref" "$out/bloodlite" "$out/diskused.json"
rc=0
python3 -B tests/writefile_probe.py "$ref" "$out/bloodlite" >"$out/writefile.json" || rc=$?
test "$rc" -le 1
python3 -B -c 'import json,sys;d=json.load(open(sys.argv[1]));assert len(d["cases"])==65 and d["summary"]["steps"]==117' "$out/writefile.json"
python3 tests/file_scalars.py "$ref" "$out/bloodlite" "$out/file-scalars.json"
python3 tests/native_shell.py "$ref" "$out/bloodlite" "$out/native-shell.json"
python3 tests/function_catalog.py "$ref" "$out/bloodlite" "$out/functions.json"
python3 tests/random_compare.py "$ref" "$out/bloodlite" "$out/random.json"
python3 tests/explain_parent.py "$ref" "$out/bloodlite"
python3 tests/wal_create.py "$ref" "$out/bloodlite" --report "$out/wal_create.json"
python3 tests/deep_catalog.py "$ref" "$out/bloodlite" "$out/deep.json"
python3 tests/without_trunks.py "$ref" "$out/bloodlite" --report "$out/trunks.json"
python3 tests/without_trunks.py "$ref" "$out/bloodlite" --stress --report "$out/trunk-stress.json"
python3 tests/clone_compare.py "$ref" "$out/bloodlite" "$out/clone.json"
python3 tests/clone_compare.py "$ref" "$out/bloodlite" "$out/clone-stress.json" --stress
python3 tests/clone_extra.py "$ref" "$out/bloodlite"

(cd "$out" && python3 "$root/tests/schema_scalars.py" "$ref" "$out/bloodlite")
python3 tests/widths.py "$ref" "$out/bloodlite" "$out/widths.json"
python3 tests/catalog_frames.py "$ref" "$out/bloodlite" "$out/catalog_frames.json"
python3 tests/catalog_promotions.py "$ref" "$out/bloodlite" "$out/promotions.json"
(cd "$out" && python3 "$root/tests/shell_digests.py" "$ref" "$out/bloodlite")
(cd "$out" && python3 "$root/tests/qualified_objects.py" "$ref" "$out/bloodlite")
for extra in "" "--stress";do
    python3 tests/insert_levels.py "$ref" "$out/bloodlite" $extra --report "$out/insert-levels$extra.json"
done
python3 tests/insert_parent_open.py "$ref" "$out/bloodlite" --report "$out/insert-parent-open.json"
python3 tests/insert_parent_matrix.py "$ref" "$out/bloodlite" --report "$out/insert-parent-matrix.json"
width_failed=0
for branch in ordinary defaults; do
    key=()
    if [ "$branch" = defaults ];then key=(--defaults);fi
    python3 tests/width_edits.py "$ref" "$out/bloodlite" "${key[@]}" --report "$out/width-$branch.json" || width_failed=1
    python3 tests/width_edits.py "$ref" "$out/bloodlite" "${key[@]}" --stress --report "$out/width-$branch-stress.json" || width_failed=1
done
for sub in normal tx; do
    tx=()
    if [ "$sub" = tx ];then tx=(--transaction);fi
    python3 tests/outlier_insert.py "$ref" "$out/bloodlite" "${tx[@]}" --report "$out/outlier-$sub.json"
    python3 tests/outlier_insert.py "$ref" "$out/bloodlite" "${tx[@]}" --stress --report "$out/outlier-$sub-stress.json"
done
for trial in baseline stress; do
    more=()
    if [ "$trial" = stress ]; then more=(--stress); fi
    python3 tests/catalog_freelist.py "$ref" "$out/bloodlite" "${more[@]}" --report "$out/freelist-$trial.json"
    python3 tests/branch_compare.py "$ref" "$inc" "$so" "$out" "${more[@]}" --report "$out/branch-$trial.json"
done
python3 tests/prepared_pages.py "$inc" "$so" "$out" "$out/prepared_pages.json"
python3 tests/aggregate_prepare.py "$inc" "$so" "$out" "$out/aggregate_prepare.json"
rc=0
(cd "$out"; python3 -B "$OLDPWD/tests/delete_window.py" "$ref" "$out/bloodlite") || rc=$?
test "$rc" = 1
python3 -B -c 'import json,sys;d=json.load(open(sys.argv[1]));assert len(d["cases"])==120 and d["steps"]==360 and d["passed"]==104' "$out/delete-window.json"
python3 tests/packed_recovery.py "$inc" "$so" "$out" "$out/packed-recovery.json"
for t in update_reopen76 branch_gap update_failures; do
    python3 "tests/$t.py" "$ref" "$previous/../bloodlite" "$out/bloodlite" "$out/${t//_/-}.json"
done
python3 tests/packed_lease.py "$inc" "$so" "$out" "$out/packed-lease.json"
python3 tests/point_prepare.py "$inc" "$so" "$out" "$out/point_prepare.json"
root="$PWD"
(cd "$out" && python3 "$root/tests/first_table.py" "$ref" "$out/bloodlite" "$inc" "$so" "$out")
for lib in blood sql; do
    if [ "$lib" = sql ]; then headers="$inc"; archive="$so"; else headers="$out"; archive="$out/libbloodlite_compat.a";fi
    cc -std=c11 -O2 -Wall -Wextra -Werror -I"$headers" tests/random_api.c "$archive" -lpthread -ldl -lm -o "$out/random-$lib"
    "$out/random-$lib"
    cc -std=c11 -O2 -Wall -Wextra -I"$headers" tests/retained.c "$archive" -lpthread -ldl -lm -o "$out/retained-$lib"
    "$out/retained-$lib" >"$out/$lib.out" 2>"$out/$lib.err"
done
cmp "$out/blood.out" "$out/sql.out"
cmp "$out/blood.err" "$out/sql.err"
python3 tests/single_insert.py "$ref" "$out/bloodlite" --json "$out/single.json"
python3 tests/batch_insert.py "$ref" "$out/bloodlite" --header "$inc" --library "$so" --compat "$out" --report "$out/batch_insert.json"
python3 tests/small_insert.py "$ref" "$out/bloodlite" "$inc" "$so" "$out" --report "$out/small_insert.json"
python3 tests/session_setup.py "$ref" "$inc" "$so" "$out" --report "$out/session-setup.json"
python3 tests/session_setup.py "$ref" "$inc" "$so" "$out" --gaps --report "$out/session-gaps.json"
python3 tests/append_extrema.py "$ref" "$inc" "$so" "$out" --report "$out/append-extrema.json"
python3 tests/compact_stage.py "$ref" "$inc" "$so" "$out" --report "$out/compact-stage.json"
python3 tests/reprepare_insert.py "$ref" "$inc" "$so" "$out" --report "$out/reprepare-insert.json"
python3 tests/statement_random_gaps.py "$ref" "$out/bloodlite" "$out/statement-random-gaps.json"
python3 tests/shell_print.py "$ref" "$out/bloodlite" "$out/shell-print.json"
python3 tests/scalar_order.py "$ref" "$out/bloodlite" "$out/scalar-order.json"
python3 tests/scalar_planner.py "$ref" "$out/bloodlite" "$out/scalar-planner.json"
(cd "$out" && python3 "$root/tests/partial_transactions.py" "$ref" "$out/bloodlite" --scan-only)

python3 tests/exec_compare.py "$ref" "$inc" "$so" "$out" --report "$out/exec.json"
python3 tests/parameter_tuples.py "$ref" "$inc" "$so" "$out" --report "$out/parameter-tuples.json"
cc -std=c11 -O2 -Wall -Wextra -Ihost tests/window_probe.c "$out/libbloodlite.a" -lpthread -ldl -lm -o "$out/window-probe"
python3 tests/round_boundaries.py "$ref" "$previous/../bloodlite" "$out/bloodlite" "$out/round-boundaries.json"
# Exercise the window buffer and full-snapshot fallback with both Linux links.
for host in bloodlite dynamic; do
    prefix=""
    if [[ "$host" == dynamic ]]; then prefix=dynamic-; fi
    python3 tests/point_window.py "$ref" "$previous/../bloodlite" "$out/$host" "$out/window-probe" "$out/${prefix}point-window.json"
    python3 tests/packed_points.py "$ref" "$out/$host" "$out/window-probe" "$out/${prefix}packed-points.json"
    python3 tests/point_newline.py "$ref" "$out/$host" "$out/${prefix}point-newline.json" "$out/window-probe"
done
python3 tests/shell_text_compare.py "$ref" "$out/bloodlite" "$out/shell-text.json"
python3 tests/shell_text_gaps.py "$ref" "$out/bloodlite" "$out/text-gaps.json"
python3 tests/shell_checks.py "$ref" "$out/bloodlite" "$out/shell-checks.json"
python3 tests/shell_controls.py "$ref" "$out/bloodlite" "$out/shell-controls.json"
python3 tests/shell_input_edges.py "$ref" "$out/bloodlite" "$out/shell-input-edges.json"
python3 tests/statement_random.py "$ref" "$out/bloodlite" "$out/statement-random.json"
python3 tests/shell_prompt.py "$ref" "$out/bloodlite" "$out/shell-prompt.json"
for t in alter_sequence directory_changes delete_ranges delete_secure delete_multi ordered_branches ordered_branch_pages ordered_branch_single nested_branches overlap_order overlap_rowid competing competing_more width_leaf transactions partial_transactions partial_key_rewrite partial_followup leaf_actions partial_scan_order schema_dependents trigger_scope schema_binding schema_aliases rename_scopes rename_guards mutation_plans deferred_update deferred_update_gaps update_assignment_errors primary_overwrites numeric_update catalog_rename_split tuple_assignment schema_effects schema_rewrites schema_transitions;do
    (cd "$out" && python3 "$root/tests/$t.py" "$ref" "$out/bloodlite")
done
(runner="$PWD/tests/mixed_lifetime.py"; cd "$out" && python3 "$runner" "$ref" "$out/bloodlite")
python3 tests/retired_restart.py "$ref" "$out/bloodlite" "$out/retired-restart.json"
python3 tests/output_controls.py "$ref" "$out/bloodlite" "$out/output-controls.json"
python3 tests/output_routes.py "$ref" "$out/bloodlite" "$out/output-routes.json"
python3 tests/without_shuffle.py "$ref" "$out/bloodlite" "$out/without-shuffle.json"
(for t in index_files without_collations parameter_offsets readonly_dml elastic_reply fold_pages tryeval_stage tryeval_limits tryeval_stress;do (cd "$out" && python3 "$root/tests/$t.py" "$ref" "$out/bloodlite") || exit 1;done)
python3 tests/literal_pages.py "$ref" "$inc" "$so" "$out" --report "$out/literal-pages.json"
for t in shuffle_boundary retired_leaf_cases retired_leaf_reuse literal_one index_gaps index_growth index_shuffle shuffle_growth schema_shapes positional_insert released_roots literal_schema; do python3 "tests/$t.py" "$ref" "$inc" "$so" "$out" --report "$out/$t.json";done
cc -std=c11 -O2 -Wall -Wextra -Ihost tests/reply_probe.c "$out/libbloodlite.a" -lpthread -ldl -lm -o "$out/reply-probe"
"$out/reply-probe"
python3 tests/tryeval_guard.py "$out/bloodlite"
python3 tests/deferred_journal.py "$ref" "$out/bloodlite" "$out/deferred-journal.json"
(for t in insert_prefix shell_tryeval tryeval_writes;do (cd "$out" && python3 "$root/tests/$t.py" "$ref" "$out/bloodlite") || exit 1;done)
(cd "$out" && python3 "$root/tests/shell_tryeval.py" "$ref" "$out/bloodlite" --gaps)
python3 tests/crlf_profile.py "$ref" "$out/bloodlite" "$out/crlf-profile.json"
python3 tests/deferred_snapshot.py "$ref" "$inc" "$so" "$out" --report "$out/lazy.json"
python3 tests/empty_root.py "$ref" "$inc" "$so" "$out" --report "$out/empty_root.json"
python3 tests/constant_scripts.py "$ref" "$out/bloodlite" "$out/constant-scripts.json"
for t in scalar_filter packed_prefix rowid_extrema rank_projection fragment_diagnostics batch_directory batch_shuffle random_shuffle batch_reuse batch_fragments fragment_limits; do
    (cd "$out" && python3 "$root/tests/$t.py" "$ref" "$out/bloodlite")
done
cc -std=c11 -O2 -Wall -Wextra -I"$out" tests/connection_cycles.c "$out/libbloodlite_compat.a" -lpthread -ldl -lm -o "$out/check-cycles"
"$out/check-cycles"
python3 tests/single_point_open.py "$ref" "$out/bloodlite" "$out/single-point.json"
python3 tests/key_rollback.py "$ref" "$out/bloodlite" "$out/key_rollback.json"
(cd "$out" && python3 "$root/tests/query_digests.py" "$ref" "$out/bloodlite")
python3 tests/plain_definition.py "$ref" "$inc" "$so" "$out" --report "$out/simple-ddl.json"
python3 tests/long_exec.py "$ref" "$inc" "$so" "$out" --report "$out/long.json"
(cd "$out" && python3 "$root/tests/batch_order.py" "$ref" "$out/bloodlite")
for optname in abi bound wide prepared; do
    flag=()
    if [ "$optname" != abi ];then flag=("--$optname");fi
    python3 tests/abi_compare.py "$ref" "$inc" "$so" "$out" "${flag[@]}" --report "$out/$optname.json"
done
rc=0
python3 -B tests/writefile_probe.py "$ref" "$out/bloodlite" --private >"$out/writefile-private.json" || rc=$?
test "$rc" -le 1
python3 -B tests/export_history.py "$ref" "$out/bloodlite" >"$out/export-history.json"
for t in aggregate_retained retained_select select_dependency select_cursor select_shadow live_integer idle_status staged_directory inline_record direct_scalar aggregate_reprepare aggregate_affinity;do
    python3 tests/"$t.py" "$ref" "$inc" "$so" "$out" --report "$out/${t//_/-}.json"
done
python3 tests/expire.py "$ref" "$out/bloodlite" "$out/expire.json"
node tests/preview-directory.cjs "$out/bloodlite"
node tests/preview-migrations.cjs "$out/bloodlite"
node tests/preview-nested.cjs "$out/bloodlite"
node tests/preview-order.cjs "$out/bloodlite"
node tests/preview-edits.cjs "$out/bloodlite"
node tests/preview-partial.cjs "$out/bloodlite"
node tests/preview-shuffle.cjs "$out/bloodlite"
if [ "$width_failed" -ne 0 ];then echo "Width edits failed. Results retained in $out" >&2;exit 1;fi
find bench -maxdepth 1 -type f -exec cp -t "$out/" {} +
cd "$out"
flags=(-std=c11 -O2 -Wall -Wextra -Werror)
cc "${flags[@]}" -I"$inc" client.c "$so" -lpthread -ldl -lm -o sql-client
cc "${flags[@]}" -I"$stable/compat" client.c "$stable/compat/libbloodlite_compat.a" -lpthread -ldl -lm -o stable-client
cc "${flags[@]}" -I. client.c libbloodlite_compat.a -lpthread -ldl -lm -o blood-client
cc "${flags[@]}" -I"$inc" cpu-client.c "$so" -lpthread -ldl -lm -o cpu-sql
cc "${flags[@]}" -I"$stable/compat" cpu-client.c "$stable/compat/libbloodlite_compat.a" -lpthread -ldl -lm -o cpu-stable
cc "${flags[@]}" -I. cpu-client.c libbloodlite_compat.a -lpthread -ldl -lm -o cpu-new
runner=(python3)
if [ -n "${CPUS:-}" ]; then runner=(taskset -c "$CPUS" python3);fi
"${runner[@]}" embedded.py "$ref" sql-client blood-client newapi.json --reps 15 --warmups 3
"${runner[@]}" cli.py "$opt" ./bloodlite newcli.json --reps 15 --warmups 3
"${runner[@]}" order_limit_batch.py "$opt" "$stable/bloodlite" ./bloodlite newbatch.json 12 20
"${runner[@]}" cpu24.py cpu-sql cpu-stable cpu-new newcpu.json
"${runner[@]}" scale.py sql-client stable-client blood-client scale.json
if [ -n "${CPUS:-}" ]; then
    taskset -c "$CPUS" bash cycle-replay.sh "$inc" "$so" "$stable/compat" .
else
    bash cycle-replay.sh "$inc" "$so" "$stable/compat" .
fi
"${runner[@]}" cli.py "$opt" ./dynamic paritycli.json --reps 15 --warmups 3
if [ -n "${CPUS:-}" ]; then
    taskset -c "$CPUS" bash roundtrip.sh "$inc" "$so" "$previous" . roundtrip.json
else
    bash roundtrip.sh "$inc" "$so" "$previous" . roundtrip.json
fi
python3 target.py . --json targets.json

