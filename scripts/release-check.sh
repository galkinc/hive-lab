#!/bin/sh
# release-check.sh - the gate before a release: everything, from a clean clone of the COMMITTED repository.
#
# Usage: sh scripts/release-check.sh [--denylist FILE]
#   --denylist FILE   private terms that must not appear anywhere (kept OUTSIDE the repository), one per line;
#                     also read from HIVE_LEAK_DENYLIST. The list is never committed.
# Steps: unit tests, validator self-test, example workspace, experiments, leak sweep (tree and history),
#        setup.sh and update.sh tests, demo, working-tree cleanliness.
# Exit 0 and RESULT: PASS only when every step passes. Environment: HIVE_PYTHON, HIVE_E4_ROUNDS.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
denylist="${HIVE_LEAK_DENYLIST:-}"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --denylist) [ "$#" -ge 2 ] || { echo "--denylist needs a file" >&2; exit 2; }; denylist=$2; shift 2 ;;
        --help|-h) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done
if [ -n "$denylist" ] && [ ! -f "$denylist" ]; then
    echo "denylist not found: $denylist" >&2
    exit 2
fi
[ -z "$denylist" ] || denylist="$(cd "$(dirname "$denylist")" && pwd)/$(basename "$denylist")"   # absolute: the checks cd

py=""
for candidate in "${HIVE_PYTHON:-}" python3 python; do
    [ -n "$candidate" ] || continue
    if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        py=$candidate
        break
    fi
done
[ -n "$py" ] || { echo "Python 3.9+ not found; set HIVE_PYTHON" >&2; exit 2; }
export HIVE_PYTHON="$py"

tmp=$(mktemp -d "${TMPDIR:-/tmp}/hive-release.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
failed=0
passed=0

step() { # description, command...
    desc=$1
    shift
    printf '==> %s\n' "$desc"
    if "$@" >"$tmp/step.log" 2>&1; then
        passed=$((passed + 1))
        printf '    ok   %s\n' "$(tail -n 1 "$tmp/step.log" | cut -c1-110)"
    else
        failed=$((failed + 1))
        printf '    FAIL\n'
        tail -n 25 "$tmp/step.log" | sed 's/^/    | /'
    fi
}

# the working tree must be committed: the checks below run on a clone of HEAD
if [ -n "$(git -C "$here" status --porcelain)" ]; then
    printf 'FAIL the working tree has uncommitted changes; commit them first (the checks run on HEAD)\n'
    git -C "$here" status --short | sed 's/^/    /'
    printf '\nRESULT: FAIL\n'
    exit 1
fi

git clone -q "$here" "$tmp/clone"
cd "$tmp/clone"

step "unit tests (parser, validator, lock, patterns, example, prompts, documentation)" \
    "$py" -m unittest discover -s tools/tests -p "test*.py"
step "validator self-test" "$py" tools/hive-check.py selftest
step "example workspace passes every check" "$py" tools/hive-check.py all examples/seed-library
step "experiments still hold" sh scripts/run-experiments.sh
step "leak sweep self-test" sh scripts/test-leak-sweep.sh
if [ -n "$denylist" ]; then
    step "leak sweep: tree and history, with the private denylist" sh scripts/leak-sweep.sh --history --denylist "$denylist"
else
    step "leak sweep: tree and history (no private denylist given)" sh scripts/leak-sweep.sh --history
fi
step "setup.sh from a clean clone" sh scripts/test-setup.sh
step "update.sh against two release tags" sh scripts/test-update.sh
step "demo runs end to end" sh scripts/demo.sh

printf '\n%s step(s) passed, %s failed\n' "$passed" "$failed"
if [ "$failed" -eq 0 ]; then
    printf 'RESULT: PASS\n'
    exit 0
fi
printf 'RESULT: FAIL\n'
exit 1
