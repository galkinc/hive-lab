#!/bin/sh
# test-update.sh - test update.sh against a local bare repository that carries two release tags.
# It clones the COMMITTED repository, tags it v1.0.0, builds a v1.0.1 that changes docs, removes a managed file,
# adds a migration and a changelog entry, then upgrades a workspace from one to the other.
# Usage: sh scripts/test-update.sh       Exit 0 and RESULT: PASS when every check holds.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/hive-test-update.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
pass=0
failed=0

ok() { pass=$((pass + 1)); printf 'ok   %s\n' "$1"; }
bad() { failed=$((failed + 1)); printf 'FAIL %s\n' "$1"; }
contains() { grep -q -- "$2" "$1"; }
g() { git -c user.name=hive-test -c user.email=test@example.com "$@"; }

git clone -q "$here" "$tmp/work"
cd "$tmp/work"
g tag -f v1.0.0 >/dev/null
git init -q --bare "$tmp/origin.git"
g push -q "$tmp/origin.git" HEAD:refs/heads/main
g push -q "$tmp/origin.git" v1.0.0

ws="$tmp/ws"
HIVE_SOURCE_URL="$tmp/origin.git" sh "$tmp/work/scripts/setup.sh" --no-selftest "$ws" >"$tmp/out" 2>&1 \
    && ok "workspace set up from v1.0.0" || { bad "workspace set up from v1.0.0"; cat "$tmp/out"; }
[ "$(cat "$ws/.hive/source")" = "$tmp/origin.git" ] && ok "the update source is recorded" || bad "the update source is recorded"

# --- nothing newer yet ---
status=0; sh "$ws/.hive/update.sh" --check >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && contains "$tmp/out" "up to date at 1.0.0" && ok "--check: up to date" || { bad "--check: up to date"; cat "$tmp/out"; }
status=0; sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && contains "$tmp/out" "Already at 1.0.0" && contains "$tmp/out" " 0 added, 0 updated" \
    && ok "update with nothing newer changes nothing" || { bad "update with nothing newer changes nothing"; cat "$tmp/out"; }

# --- release v1.0.1 ---
cd "$tmp/work"
printf '1.0.1\n' >VERSION
printf '\nA line added in 1.0.1 to the merge gates document.\n' >>pattern/merge-gates.md
printf '\nA line added in 1.0.1 to the concurrency document.\n' >>pattern/concurrency.md
printf '# Release notes template\n\nNew in 1.0.1.\n' >pattern/release-notes-template.md
git rm -q pattern/receipt-schema.md
cat >migrations/0002-record-note.sh <<'EOF'
#!/bin/sh
# 0002: test migration. Records that it ran. Idempotent; honours dry run.
set -eu
ws=${HIVE_WORKSPACE:?}
echo "recording migration 0002 (schema ${HIVE_FROM_SCHEMA} -> ${HIVE_TO_SCHEMA})"
[ "${HIVE_DRY_RUN:-0}" -eq 1 ] || : >"$ws/.hive/migrated-0002"
EOF
cat >CHANGELOG.md <<'EOF'
# Changelog

## [1.0.1] - 2026-12-20

- Test release: docs changed, a prompt removed, migration 0002 added.

## [1.0.0] - 2026-12-11

- First release.
EOF
g add -A
g commit -q -m "Release 1.0.1 (test fixture)"
g tag v1.0.1
g push -q "$tmp/origin.git" HEAD:refs/heads/main
g push -q "$tmp/origin.git" v1.0.1
cd "$here"

# local state before the update: one managed file modified (and also changed by the release), AGENTS.md edited
printf '\nMy local note on concurrency.\n' >>"$ws/.hive/pattern/concurrency.md"
printf '\nMy own rule.\n' >>"$ws/AGENTS.md"
cp "$ws/AGENTS.md" "$tmp/agents.mine"
cp "$ws/.hive/pattern/concurrency.md" "$tmp/concurrency.mine"
cp "$ws/.hive/manifest" "$tmp/manifest.before"

# --- check ---
status=0; sh "$ws/.hive/update.sh" --check >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 10 ] && contains "$tmp/out" "update available: 1.0.0 -> 1.0.1" && ok "--check reports the update (exit 10)" || { bad "--check reports the update (exit 10)"; cat "$tmp/out"; }

# --- dry run ---
status=0; sh "$ws/.hive/update.sh" --dry-run >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && ok "--dry-run exits 0" || { bad "--dry-run exits 0"; cat "$tmp/out"; }
contains "$tmp/out" "update   .hive/pattern/merge-gates.md" && contains "$tmp/out" "add      .hive/pattern/release-notes-template.md" \
    && contains "$tmp/out" "remove   .hive/pattern/receipt-schema.md" && ok "--dry-run lists what would change" || { bad "--dry-run lists what would change"; cat "$tmp/out"; }
[ "$(tr -d ' \r\n' <"$ws/.hive/version")" = "1.0.0" ] && cmp -s "$tmp/manifest.before" "$ws/.hive/manifest" \
    && [ ! -e "$ws/.hive/migrated-0002" ] && [ ! -e "$ws/.hive/pattern/release-notes-template.md" ] \
    && ok "--dry-run changes nothing" || bad "--dry-run changes nothing"

# --- real update ---
status=0; sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && ok "update exits 0" || { bad "update exits 0"; cat "$tmp/out"; }
[ "$(tr -d ' \r\n' <"$ws/.hive/version")" = "1.0.1" ] && ok "version is now 1.0.1" || bad "version is now 1.0.1"
[ "$(tr -d ' \r\n' <"$ws/.hive/schema")" = "2" ] && ok "schema is now 2" || bad "schema is now 2"
[ -f "$ws/.hive/migrated-0002" ] && contains "$tmp/out" "recording migration 0002" && ok "the pending migration ran" || bad "the pending migration ran"
contains "$ws/.hive/pattern/merge-gates.md" "added in 1.0.1" && ok "an unmodified managed file was updated" || bad "an unmodified managed file was updated"
[ -f "$ws/.hive/pattern/release-notes-template.md" ] && ok "a new managed file was added" || bad "a new managed file was added"
[ ! -e "$ws/.hive/pattern/receipt-schema.md" ] && ok "a managed file dropped by the release was removed" || bad "a managed file dropped by the release was removed"
cmp -s "$tmp/concurrency.mine" "$ws/.hive/pattern/concurrency.md" && ok "a locally modified managed file was kept" || bad "a locally modified managed file was kept"
[ -f "$ws/.hive/pattern/concurrency.md.hive-new" ] && contains "$ws/.hive/pattern/concurrency.md.hive-new" "added in 1.0.1 to the concurrency" \
    && ok "the release version was written as .hive-new" || bad "the release version was written as .hive-new"
cmp -s "$tmp/agents.mine" "$ws/AGENTS.md" && ok "AGENTS.md (yours) is untouched" || bad "AGENTS.md (yours) is untouched"
contains "$tmp/out" "What changed since 1.0.0" && contains "$tmp/out" "Test release: docs changed" && ok "the changelog entries are printed" || bad "the changelog entries are printed"
contains "$tmp/out" "concurrency.md.hive-new" && ok "the .hive-new files are listed for review" || bad "the .hive-new files are listed for review"
contains "$tmp/out" "RESULT: PASS" && ok "the updated workspace passes its checks" || bad "the updated workspace passes its checks"

# --- re-run is a no-op ---
cp "$ws/.hive/manifest" "$tmp/manifest.after"
status=0; sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && contains "$tmp/out" "Already at 1.0.1" && contains "$tmp/out" " 0 added, 0 updated" \
    && ok "re-running the update changes nothing" || { bad "re-running the update changes nothing"; cat "$tmp/out"; }
cmp -s "$tmp/manifest.after" "$ws/.hive/manifest" && ok "the manifest is stable across re-runs" || bad "the manifest is stable across re-runs"
cmp -s "$tmp/concurrency.mine" "$ws/.hive/pattern/concurrency.md" && ok "your modified file is still kept after re-run" || bad "your modified file is still kept after re-run"
status=0; sh "$ws/.hive/update.sh" --check >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && contains "$tmp/out" "up to date at 1.0.1" && ok "--check: up to date after the update" || bad "--check: up to date after the update"

# --- repair at the same version ---
rm "$ws/tools/hivelib/core.py"
status=0; sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -eq 0 ] && [ -f "$ws/tools/hivelib/core.py" ] && ok "update repairs a deleted managed file" || bad "update repairs a deleted managed file"

# --- refusals ---
status=0; sh "$ws/.hive/update.sh" --to v1.0.0 >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && contains "$tmp/out" "downgrades are not supported" && ok "downgrades are refused" || bad "downgrades are refused"
status=0; HIVE_REPO_URL="$tmp/does-not-exist.git" sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && contains "$tmp/out" "no release tags" && ok "an unreachable source is an error" || bad "an unreachable source is an error"
mkdir -p "$tmp/plain"
status=0; sh "$ws/.hive/update.sh" --workspace "$tmp/plain" >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && contains "$tmp/out" "not a Hive workspace" && ok "a plain folder is refused" || bad "a plain folder is refused"
status=0; sh "$ws/.hive/update.sh" --bogus >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && ok "an unknown option is refused" || bad "an unknown option is refused"

# --- hostile or sloppy environments ---
status=0; HIVE_UPDATE_REEXEC=1 HIVE_UPDATE_HOME=/nonexistent sh "$ws/.hive/update.sh" --check >"$tmp/out" 2>&1 || status=$?
[ -f "$ws/.hive/update.sh" ] && ok "a stray HIVE_UPDATE_* variable cannot make update.sh delete itself" || bad "a stray HIVE_UPDATE_* variable cannot make update.sh delete itself"
status=0; HIVE_REPO_URL="--upload-pack=touch /tmp/hive-pwned" sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && contains "$tmp/out" "unsupported update source" && ok "a source URL that looks like an option is refused" || bad "a source URL that looks like an option is refused"
status=0; HIVE_REPO_URL="ext::sh -c touch% /tmp/hive-pwned" sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && contains "$tmp/out" "unsupported update source" && ok "a remote-helper URL is refused" || bad "a remote-helper URL is refused"
status=0; HIVE_REPO_URL="https://someone:topsecret@127.0.0.1:9/none.git" sh "$ws/.hive/update.sh" --check >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && ! contains "$tmp/out" "topsecret" && ok "credentials in the source URL are not printed" || bad "credentials in the source URL are not printed"
# --- tag and VERSION must agree ---
cd "$tmp/work"
g tag v1.0.2 >/dev/null
g push -q "$tmp/origin.git" v1.0.2
cd "$here"
status=0; sh "$ws/.hive/update.sh" >"$tmp/out" 2>&1 || status=$?
[ "$status" -ne 0 ] && contains "$tmp/out" "must match its VERSION" && ok "a tag that does not match its VERSION is refused" || { bad "a tag that does not match its VERSION is refused"; cat "$tmp/out"; }
[ "$(tr -d ' \r\n' <"$ws/.hive/version")" = "1.0.1" ] && ok "a refused update leaves the version as it was" || bad "a refused update leaves the version as it was"

printf '\n%s passed, %s failed\n' "$pass" "$failed"
if [ "$failed" -eq 0 ]; then
    printf 'RESULT: PASS\n'
    exit 0
fi
printf 'RESULT: FAIL\n'
exit 1
