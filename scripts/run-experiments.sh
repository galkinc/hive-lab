#!/bin/sh
# run-experiments.sh - run the experiments in experiments/ and report whether each hypothesis still holds.
#
# Usage: sh scripts/run-experiments.sh [--write] [name ...]
#   --write   also write each experiment's report to experiments/<name>/result.md
#   name      run only these experiments (for example e1-validator-mutations); default: all
# Environment: HIVE_PYTHON (interpreter), HIVE_E4_ROUNDS (rounds for e4-double-claim, default 100).
# Exit 0 when every experiment's own pass condition holds, 1 otherwise, 2 on a usage problem.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
write=0
names=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --write) write=1; shift ;;
        --help|-h) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) echo "unknown option: $1" >&2; exit 2 ;;
        *) names="$names $1"; shift ;;
    esac
done

py=""
for candidate in "${HIVE_PYTHON:-}" python3 python; do
    [ -n "$candidate" ] || continue
    if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        py=$candidate
        break
    fi
done
[ -n "$py" ] || { echo "Python 3.9+ not found; set HIVE_PYTHON" >&2; exit 2; }

if [ -z "$names" ]; then
    for dir in "$here"/experiments/e[0-9]*; do
        [ -d "$dir" ] && names="$names $(basename "$dir")"
    done
fi

failed=0
out=""
trap '[ -z "$out" ] || rm -f "$out" "$out.err"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
for name in $names; do
    dir="$here/experiments/$name"
    [ -f "$dir/run.py" ] || { echo "no such experiment: $name" >&2; exit 2; }
    extra=""
    [ "$name" != "e4-double-claim" ] || extra="${HIVE_E4_ROUNDS:-100}"
    printf '==> %s\n' "$name"
    out=$(mktemp "${TMPDIR:-/tmp}/hive-exp.XXXXXX")
    status=0
    "$py" "$dir/run.py" $extra >"$out" 2>"$out.err" || status=$?
    if [ "$status" -eq 0 ]; then
        printf '    pass condition met\n'
    else
        printf '    FAILED (exit %s)\n' "$status"
        sed 's/^/    | /' "$out" | tail -n 25
        sed 's/^/    ! /' "$out.err" | tail -n 10
        failed=$((failed + 1))
    fi
    if [ "$write" -eq 1 ] && [ "$status" -eq 0 ]; then
        tr -d '\r' <"$out" >"$dir/result.md"
        printf '    wrote experiments/%s/result.md\n' "$name"
    fi
    rm -f "$out" "$out.err"
done

if [ "$failed" -eq 0 ]; then
    printf '\nRESULT: PASS\n'
    exit 0
fi
printf '\nRESULT: FAIL (%s experiment(s))\n' "$failed"
exit 1
