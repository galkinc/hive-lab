#!/bin/sh
# test-setup.sh - test setup.sh from a clean clone of the COMMITTED repository (uncommitted files are not tested).
# Usage: sh scripts/test-setup.sh        Exit 0 and RESULT: PASS when every check holds.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/hive-test-setup.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
pass=0
failed=0

ok() { pass=$((pass + 1)); printf 'ok   %s\n' "$1"; }
bad() { failed=$((failed + 1)); printf 'FAIL %s\n' "$1"; }
check() { # description, command...
    desc=$1
    shift
    if "$@" >/dev/null 2>&1; then ok "$desc"; else bad "$desc"; fi
}
contains() { grep -q -- "$2" "$1"; }

py=""
for candidate in "${HIVE_PYTHON:-}" python3 python; do
    [ -n "$candidate" ] || continue
    if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        py=$candidate
        break
    fi
done
[ -n "$py" ] || { echo "no working Python 3.9+; set HIVE_PYTHON"; exit 2; }

git clone -q "$here" "$tmp/clone"
setup="$tmp/clone/scripts/setup.sh"
ws="$tmp/ws"

# --- usage ---
status=0; sh "$setup" --help >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && contains "$tmp/out" "Usage:" && ok "--help prints usage" || bad "--help prints usage"
status=0; sh "$setup" >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && ok "missing target is an error" || bad "missing target is an error"

# --- dry run changes nothing ---
status=0; sh "$setup" --dry-run "$ws" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && [ ! -e "$ws" ] && ok "dry run creates nothing" || bad "dry run creates nothing"

# --- fresh setup ---
status=0; sh "$setup" "$ws" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && ok "fresh setup exits 0" || { bad "fresh setup exits 0"; cat "$tmp/out"; }
contains "$tmp/out" "RESULT: PASS" && ok "setup ran the self-test and the workspace check" || bad "setup ran the self-test and the workspace check"
for f in AGENTS.md .gitignore tools/hive-check.py tools/hive-run.py tools/hivelib/cli.py tools/hivelib/miniyaml.py \
         .hive/version .hive/schema .hive/source .hive/manifest .hive/update.sh .hive/pattern/concurrency.md \
         .hive/templates/contract-instance.yaml .hive/prompts/generic.md .hive/docs/validator.md \
         contracts/.gitkeep artifacts/.gitkeep knowledge/.gitkeep journal/decisions/.gitkeep logs/.gitkeep; do
    check "creates $f" test -e "$ws/$f"
done
[ "$(tr -d ' \r\n' <"$ws/.hive/version")" = "$(tr -d ' \r\n' <"$here/VERSION")" ] && ok "records the release version" || bad "records the release version"
check "tests are not copied into the workspace" test ! -e "$ws/tools/tests"
check "tmp/ exists and is git-ignored" grep -q '^tmp/$' "$ws/.gitignore"

# --- the installed tools work ---
status=0; (cd "$ws" && "$py" tools/hive-check.py all . >"$tmp/out" 2>&1) || status=$?
[ "$status" -eq 0 ] && ok "hive-check all passes on the new workspace" || bad "hive-check all passes on the new workspace"
status=0; (cd "$ws" && "$py" tools/hive-check.py selftest >"$tmp/out" 2>&1) || status=$?
[ "$status" -eq 0 ] && ok "hive-check selftest passes inside the workspace" || bad "hive-check selftest passes inside the workspace"

# every command path named in the shipped prompts exists in the workspace
missing=0
for prompt in "$ws"/.hive/prompts/*.md; do
    for rel in $(grep -o 'python3 tools/[a-z-]*\.py' "$prompt" | sed 's/^python3 //' | sort -u); do
        [ -e "$ws/$rel" ] || { missing=1; echo "  missing $rel (named in $(basename "$prompt"))"; }
    done
done
[ "$missing" -eq 0 ] && ok "every tool named in the prompts exists in the workspace" || bad "every tool named in the prompts exists in the workspace"

# the constitution points at files that exist
missing=0
for rel in $(grep -oE '\.hive/(pattern|templates)/[a-z-]+\.[a-z]+' "$ws/AGENTS.md" | sort -u); do
    [ -e "$ws/$rel" ] || { missing=1; echo "  AGENTS.md names $rel, which does not exist"; }
done
[ "$missing" -eq 0 ] && ok "AGENTS.md only names files that exist" || bad "AGENTS.md only names files that exist"

# --- re-run is a no-op ---
cp "$ws/.hive/manifest" "$tmp/manifest.before"
status=0; sh "$setup" "$ws" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && ok "re-run exits 0" || bad "re-run exits 0"
contains "$tmp/out" " 0 added, 0 updated" && ok "re-run adds and updates nothing" || { bad "re-run adds and updates nothing"; cat "$tmp/out"; }
cmp -s "$tmp/manifest.before" "$ws/.hive/manifest" && ok "re-run leaves the manifest identical" || bad "re-run leaves the manifest identical"
[ -z "$(find "$ws" -name '*.hive-new')" ] && ok "re-run writes no .hive-new files" || bad "re-run writes no .hive-new files"
! contains "$tmp/out" "Next steps" && ok "re-run does not repeat the first-time next steps" || bad "re-run does not repeat the first-time next steps"

# --- your changes are respected ---
printf '\n# my local tweak\n' >>"$ws/tools/hive-check.py"
printf '\nMy own rule.\n' >>"$ws/AGENTS.md"
cp "$ws/AGENTS.md" "$tmp/agents.mine"
cp "$ws/tools/hive-check.py" "$tmp/check.mine"
status=0; sh "$setup" "$ws" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && ok "re-run with local changes exits 0" || bad "re-run with local changes exits 0"
cmp -s "$tmp/agents.mine" "$ws/AGENTS.md" && ok "AGENTS.md (yours) is untouched" || bad "AGENTS.md (yours) is untouched"
cmp -s "$tmp/check.mine" "$ws/tools/hive-check.py" && ok "a modified managed file is kept" || bad "a modified managed file is kept"
contains "$tmp/out" "keep     tools/hive-check.py" && ok "the kept file is reported" || bad "the kept file is reported"

# --- a deleted managed file is repaired ---
rm "$ws/tools/hivelib/cli.py"
status=0; sh "$setup" "$ws" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && [ -f "$ws/tools/hivelib/cli.py" ] && ok "a deleted managed file is restored" || bad "a deleted managed file is restored"

# --- a failing validator makes setup fail ---
git clone -q "$here" "$tmp/clone-broken"
printf 'import sys\nsys.exit(1)\n' >"$tmp/clone-broken/tools/hive-check.py"
status=0; sh "$tmp/clone-broken/scripts/setup.sh" "$tmp/ws-broken" >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && contains "$tmp/out" "self-test failed" && ok "a failing validator self-test fails the setup" || { bad "a failing validator self-test fails the setup"; tail -n 5 "$tmp/out"; }

# --- credentials are never recorded ---
status=0; HIVE_SOURCE_URL="https://someone:topsecret@example.com/x/hive-lab.git" sh "$setup" --no-selftest "$tmp/ws-cred" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && ! grep -rq "topsecret" "$tmp/ws-cred/.hive" "$tmp/out" && contains "$tmp/ws-cred/.hive/source" "https://example.com/x/hive-lab.git" \
    && ok "credentials in the source URL are not recorded or printed" || bad "credentials in the source URL are not recorded or printed"

# --- an existing project keeps its own files ---
mkdir -p "$tmp/project"
printf 'node_modules/\n' >"$tmp/project/.gitignore"
status=0; sh "$setup" --no-selftest "$tmp/project" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && [ ! -e "$tmp/project/.gitattributes" ] && ok "setup does not create .gitattributes in a project" || bad "setup does not create .gitattributes in a project"
[ "$(cat "$tmp/project/.gitignore")" = "node_modules/" ] && contains "$tmp/out" "add these lines to your .gitignore" \
    && ok "an existing .gitignore is left alone and the missing lines are named" || bad "an existing .gitignore is left alone and the missing lines are named"

# --- an unsafe path in a hand-edited manifest is never removed ---
printf 'x\n' >"$tmp/outside-file"
printf '%s  ../outside-file\n' "0000000000000000000000000000000000000000000000000000000000000000" >>"$ws/.hive/manifest"
status=0; sh "$setup" --no-selftest "$ws" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && [ -f "$tmp/outside-file" ] && contains "$tmp/out" "unsafe path in the manifest" && ok "an unsafe manifest path is skipped, not deleted" || bad "an unsafe manifest path is skipped, not deleted"
# --- adopting an existing workspace ---
mkdir -p "$tmp/old"
printf '# AGENTS.md\nNever add status fields inside artifact files.\n' >"$tmp/old/AGENTS.md"
status=0; sh "$setup" "$tmp/old" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && ok "adopting an existing workspace exits 0" || bad "adopting an existing workspace exits 0"
[ "$(cat "$tmp/old/AGENTS.md" | wc -l | tr -d ' ')" = "2" ] && ok "the existing AGENTS.md is untouched" || bad "the existing AGENTS.md is untouched"
contains "$tmp/out" "forbids status fields" && ok "adoption prints the v0 note" || bad "adoption prints the v0 note"
check "adoption records .hive/version" test -f "$tmp/old/.hive/version"

# --- a broken HIVE_PYTHON falls through to the next candidate (only if another interpreter works) ---
fallback=""
for candidate in python3 python; do
    if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then fallback=$candidate; break; fi
done
if [ -n "$fallback" ]; then
    printf '#!/bin/sh\nexit 1\n' >"$tmp/fake-python"
    chmod +x "$tmp/fake-python"
    status=0; HIVE_PYTHON="$tmp/fake-python" sh "$setup" --dry-run "$tmp/ws-fallback" >"$tmp/out" 2>&1 || status=$?
    [ "$status" -eq 0 ] && ok "a broken HIVE_PYTHON is skipped" || bad "a broken HIVE_PYTHON is skipped"
else
    printf 'skip a broken HIVE_PYTHON is skipped (no second interpreter on PATH)\n'
fi

# --- no hidden carriage returns in shell scripts ---
cr=$(printf '\r')
crs=0
for f in "$here"/scripts/*.sh "$here"/migrations/*.sh; do
    if grep -q "$cr" "$f"; then crs=$((crs + 1)); echo "  CRLF in $f"; fi
done
[ "$crs" -eq 0 ] && ok "shell scripts use LF line endings" || bad "shell scripts use LF line endings"

printf '\n%s passed, %s failed\n' "$pass" "$failed"
if [ "$failed" -eq 0 ]; then
    printf 'RESULT: PASS\n'
    exit 0
fi
printf 'RESULT: FAIL\n'
exit 1
