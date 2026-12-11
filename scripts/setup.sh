#!/bin/sh
# setup.sh - scaffold a Hive workspace, or bring an existing one up to this release.
#
# Usage: sh scripts/setup.sh [options] <target-dir>
#
# What it does (safe to re-run; it never overwrites a file you changed):
#   * creates the folder topology (contracts, artifacts, knowledge, evidence, reviews, journal, logs, ...)
#   * installs the managed files: tools/ (hive-check, hive-run), .hive/pattern, .hive/templates,
#     .hive/prompts, .hive/docs, .hive/update.sh
#   * creates the files you own, only if they are missing: AGENTS.md, .gitignore (an existing one is left alone)
#   * records .hive/version, .hive/schema, .hive/source and .hive/manifest (sha256 of managed files)
#   * runs pending migrations (migrations/NNNN-*.sh) when the workspace is older than this release
#   * runs the validator self-test and a whole-workspace check, then prints next steps
#
# A managed file you modified is left alone. When the new release changed it too, the new version is
# written next to it as <file>.hive-new so you can merge by hand.
#
# Options:
#   --dry-run       print what would happen, change nothing
#   --git-init      run `git init` in the target when it is not inside a git repository
#   --no-selftest   skip the validator self-test and workspace check
#   --help          show this text
#
# Environment: HIVE_PYTHON (python interpreter to use), HIVE_SOURCE_URL (recorded as the update source).
# Requires: POSIX sh and Python 3.9+ (standard library only). No network access.
set -eu

dry_run=0
git_init=0
run_selftest=1
target=""
src=""
ws=""
py=""
tmpdir=""
n_added=0
n_updated=0
n_unchanged=0
n_kept=0
n_removed=0
n_created=0

usage() {
    sed -n '2,/^set -eu/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
}

step() {
    printf '\n==> %s\n' "$1"
}

info() {
    printf '    %s\n' "$1"
}

fail() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

cleanup() {
    [ -z "$tmpdir" ] || rm -rf "$tmpdir"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM

while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run) dry_run=1; shift ;;
        --git-init) git_init=1; shift ;;
        --no-selftest) run_selftest=0; shift ;;
        --help|-h) usage; exit 0 ;;
        -*) fail "unknown option: $1 (try --help)" ;;
        *)
            [ -z "$target" ] || fail "only one target directory is allowed"
            target=$1
            shift
            ;;
    esac
done
[ -n "$target" ] || fail "missing target directory (try --help)"

src=$(cd "$(dirname "$0")/.." && pwd)
for required in tools/hive-check.py tools/hive-run.py pattern/agents-template.md VERSION; do
    [ -e "$src/$required" ] || fail "this does not look like a hive-lab checkout: $src/$required is missing"
done
version=$(tr -d ' \r\n' <"$src/VERSION")

# ---------------------------------------------------------------------------------------------
# Python: the first working candidate wins. A candidate must actually run (this rejects the
# Microsoft Store stub that Windows ships under the name python3).
# ---------------------------------------------------------------------------------------------
find_python() {
    for candidate in "${HIVE_PYTHON:-}" python3 python; do
        [ -n "$candidate" ] || continue
        if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
            printf '%s' "$candidate"
            return 0
        fi
    done
    return 1
}

step "Checking prerequisites"
py=$(find_python) || fail "Python 3.9 or newer was not found. Install it, or set HIVE_PYTHON to a working interpreter."
info "python: $py ($("$py" -c 'import sys; print(sys.version.split()[0])'))"

hash_file() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | cut -d' ' -f1
    else
        "$py" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"
    fi
}

if [ "$dry_run" -eq 0 ]; then
    mkdir -p "$target" 2>/dev/null || fail "cannot create $target"
fi
if [ -d "$target" ]; then
    ws=$(cd "$target" && pwd)
else
    ws=$target
fi
tmpdir=$(mktemp -d "${TMPDIR:-/tmp}/hive-setup.XXXXXX")

old_version=""
old_schema=0
if [ -f "$ws/.hive/version" ]; then
    old_version=$(tr -d ' \r\n' <"$ws/.hive/version")
    if [ -f "$ws/.hive/schema" ]; then
        old_schema=$(tr -d ' \r\n' <"$ws/.hive/schema")
    fi
    case "$old_schema" in
        ""|*[!0-9]*) old_schema=0 ;;
    esac
fi
new_schema=1
for migration in "$src"/migrations/[0-9][0-9][0-9][0-9]-*.sh; do
    [ -e "$migration" ] || continue
    number=$(basename "$migration" | cut -c1-4 | sed 's/^0*//')
    [ -n "$number" ] || number=0
    [ "$number" -le "$new_schema" ] || new_schema=$number
done

if [ -n "$old_version" ]; then
    step "Updating workspace $ws ($old_version -> $version)"
else
    step "Setting up workspace $ws (hive-lab $version)"
fi
[ "$dry_run" -eq 0 ] || info "dry run: nothing will be written"

# ---------------------------------------------------------------------------------------------
# Helpers that respect --dry-run
# ---------------------------------------------------------------------------------------------
do_mkdir() {
    if [ ! -d "$ws/$1" ]; then
        info "create folder $1/"
        [ "$dry_run" -eq 1 ] || mkdir -p "$ws/$1"
    fi
}

keep_empty() {
    # git does not track empty folders; a .gitkeep makes the topology survive a clone
    if [ ! -e "$ws/$1/.gitkeep" ] && [ -z "$(ls -A "$ws/$1" 2>/dev/null)" ]; then
        [ "$dry_run" -eq 1 ] || : >"$ws/$1/.gitkeep"
    fi
}

install_file() { # src dest mode(managed|owned)
    from=$1
    to=$2
    [ "$dry_run" -eq 1 ] || mkdir -p "$(dirname "$ws/$to")"
    temp="$ws/$to.hive-tmp.$$"
    cp "$from" "$temp"
    mv -f "$temp" "$ws/$to"
}

# ---------------------------------------------------------------------------------------------
# Folder topology
# ---------------------------------------------------------------------------------------------
step "Folder topology"
for dir in contracts artifacts knowledge evidence reviews journal/decisions journal/discoveries journal/ideas \
           logs snapshots tmp tools .hive .hive/pattern .hive/templates .hive/prompts .hive/docs; do
    do_mkdir "$dir"
done
if [ "$dry_run" -eq 0 ]; then
    for dir in contracts artifacts knowledge evidence reviews journal/decisions journal/discoveries journal/ideas logs snapshots; do
        keep_empty "$dir"
    done
fi

# ---------------------------------------------------------------------------------------------
# Migrations (run before managed files are replaced, so they see the old layout)
# ---------------------------------------------------------------------------------------------
if [ "$old_schema" -lt "$new_schema" ]; then
    pending=0
    for migration in "$src"/migrations/[0-9][0-9][0-9][0-9]-*.sh; do
        [ -e "$migration" ] || continue
        number=$(basename "$migration" | cut -c1-4 | sed 's/^0*//')
        [ -n "$number" ] || number=0
        if [ "$number" -gt "$old_schema" ]; then
            [ "$pending" -eq 1 ] || step "Migrations (schema $old_schema -> $new_schema)"
            pending=1
            info "run $(basename "$migration")"
            if migration_output=$(HIVE_WORKSPACE="$ws" HIVE_SOURCE="$src" HIVE_DRY_RUN="$dry_run" \
                HIVE_FROM_SCHEMA="$old_schema" HIVE_TO_SCHEMA="$new_schema" sh "$migration" 2>&1); then
                [ -z "$migration_output" ] || printf '%s\n' "$migration_output" | sed 's/^/      /'
            else
                [ -z "$migration_output" ] || printf '%s\n' "$migration_output" | sed 's/^/      /'
                fail "migration $(basename "$migration") failed; the workspace was left as it was before this migration"
            fi
        fi
    done
fi

# ---------------------------------------------------------------------------------------------
# Managed files
# ---------------------------------------------------------------------------------------------
step "Managed files (tools/, .hive/)"
list="$tmpdir/managed.list"   # lines: <source-path>|<workspace-relative-dest>
: >"$list"
{
    printf '%s|%s\n' "$src/tools/hive-check.py" "tools/hive-check.py"
    printf '%s|%s\n' "$src/tools/hive-run.py" "tools/hive-run.py"
    for f in "$src"/tools/hivelib/*.py; do printf '%s|%s\n' "$f" "tools/hivelib/$(basename "$f")"; done
    for f in "$src"/pattern/*.md; do printf '%s|%s\n' "$f" ".hive/pattern/$(basename "$f")"; done
    for f in "$src"/pattern/templates/*; do printf '%s|%s\n' "$f" ".hive/templates/$(basename "$f")"; done
    for f in "$src"/prompts/*.md; do printf '%s|%s\n' "$f" ".hive/prompts/$(basename "$f")"; done
    for f in "$src"/docs/validator.md "$src"/docs/yaml-subset.md; do printf '%s|%s\n' "$f" ".hive/docs/$(basename "$f")"; done
    printf '%s|%s\n' "$src/scripts/update.sh" ".hive/update.sh"
} >"$list"

old_manifest="$ws/.hive/manifest"
new_manifest="$tmpdir/manifest.new"
: >"$new_manifest"

old_hash() {
    [ -f "$old_manifest" ] || return 0
    awk -v p="$1" '$2 == p { print $1; exit }' "$old_manifest"
}

while IFS='|' read -r from rel; do
    [ -n "$from" ] || continue
    want=$(hash_file "$from")
    have=""
    [ ! -f "$ws/$rel" ] || have=$(hash_file "$ws/$rel")
    recorded=$(old_hash "$rel")
    if [ -z "$have" ]; then
        info "add      $rel"
        [ "$dry_run" -eq 1 ] || install_file "$from" "$rel"
        n_added=$((n_added + 1))
        printf '%s  %s\n' "$want" "$rel" >>"$new_manifest"
    elif [ "$have" = "$want" ]; then
        n_unchanged=$((n_unchanged + 1))
        printf '%s  %s\n' "$want" "$rel" >>"$new_manifest"
    elif [ -n "$recorded" ] && [ "$have" = "$recorded" ]; then
        info "update   $rel"
        [ "$dry_run" -eq 1 ] || install_file "$from" "$rel"
        n_updated=$((n_updated + 1))
        printf '%s  %s\n' "$want" "$rel" >>"$new_manifest"
    else
        # modified locally (or never installed by this tool): leave it, keep the recorded hash
        n_kept=$((n_kept + 1))
        if [ -n "$recorded" ]; then
            printf '%s  %s\n' "$recorded" "$rel" >>"$new_manifest"
        else
            printf '%s  %s\n' "$want" "$rel" >>"$new_manifest"
        fi
        if [ -n "$recorded" ] && [ "$recorded" = "$want" ]; then
            info "keep     $rel (modified locally; the release did not change it)"
        else
            info "keep     $rel (modified locally; release version written to $rel.hive-new)"
            [ "$dry_run" -eq 1 ] || install_file "$from" "$rel.hive-new"
        fi
    fi
done <"$list"

# managed files that the new release no longer ships
if [ -f "$old_manifest" ]; then
    while read -r hash rel; do
        [ -n "${rel:-}" ] || continue
        case "$rel" in
            /*|*..*) info "skip     $rel (unsafe path in the manifest)"; continue ;;
        esac
        if ! awk -F'|' -v r="$rel" '$2 == r { found = 1 } END { exit !found }' "$list"; then
            if [ -f "$ws/$rel" ] && [ "$(hash_file "$ws/$rel")" = "$hash" ]; then
                info "remove   $rel (no longer part of the release)"
                [ "$dry_run" -eq 1 ] || rm -f "$ws/$rel"
                n_removed=$((n_removed + 1))
            elif [ -f "$ws/$rel" ]; then
                info "keep     $rel (no longer part of the release, but modified locally)"
                printf '%s  %s\n' "$hash" "$rel" >>"$new_manifest"
                n_kept=$((n_kept + 1))
            fi
        fi
    done <"$old_manifest"
fi

# ---------------------------------------------------------------------------------------------
# Files you own: created only when missing
# ---------------------------------------------------------------------------------------------
step "Your files (created only when missing)"
create_owned() { # source dest
    if [ -e "$ws/$2" ]; then
        info "exists   $2 (left alone)"
    else
        info "create   $2"
        [ "$dry_run" -eq 1 ] || install_file "$1" "$2"
        n_created=$((n_created + 1))
    fi
}
create_owned "$src/pattern/agents-template.md" "AGENTS.md"
if [ ! -e "$ws/.gitignore" ]; then
    info "create   .gitignore"
    if [ "$dry_run" -eq 0 ]; then
        printf '%s\n' '# scratch space; never referenced from contracts or receipts' 'tmp/' \
            '# private artifacts: folder suffix .private, file prefix p-' '*.private/' 'p-*' \
            '__pycache__/' >"$ws/.gitignore"
    fi
    n_created=$((n_created + 1))
else
    info "exists   .gitignore (left alone)"
    if ! grep -q '^tmp/' "$ws/.gitignore"; then
        info "NOTE: add these lines to your .gitignore: tmp/  *.private/  p-*  (scratch space and private artifacts must not be committed)"
    fi
fi

# ---------------------------------------------------------------------------------------------
# Bookkeeping
# ---------------------------------------------------------------------------------------------
step "Recording the installation"
source_url=${HIVE_SOURCE_URL:-}
if [ -z "$source_url" ] && command -v git >/dev/null 2>&1; then
    source_url=$(git -C "$src" config --get remote.origin.url 2>/dev/null || true)
fi
[ -n "$source_url" ] || source_url="https://github.com/galkinc/hive-lab.git"
# never record credentials: drop any user[:password]@ part of a URL
source_url=$(printf '%s' "$source_url" | sed 's|^\([A-Za-z][A-Za-z0-9+.-]*://\)[^/@]*@|\1|')
if [ "$dry_run" -eq 0 ]; then
    sort -k2 "$new_manifest" >"$ws/.hive/manifest"
    printf '%s\n' "$version" >"$ws/.hive/version"
    printf '%s\n' "$new_schema" >"$ws/.hive/schema"
    printf '%s\n' "$source_url" >"$ws/.hive/source"
fi
info "version $version, schema $new_schema, source $source_url"

if [ "$git_init" -eq 1 ] && [ "$dry_run" -eq 0 ] && command -v git >/dev/null 2>&1; then
    if ! git -C "$ws" rev-parse --git-dir >/dev/null 2>&1; then
        git -C "$ws" init -q
        info "git init"
    fi
fi

# ---------------------------------------------------------------------------------------------
# Verify
# ---------------------------------------------------------------------------------------------
if [ "$run_selftest" -eq 1 ] && [ "$dry_run" -eq 0 ]; then
    step "Verifying the installation"
    if (cd "$ws" && "$py" tools/hive-check.py selftest >"$tmpdir/selftest.out" 2>&1); then
        tail -n 2 "$tmpdir/selftest.out" | sed 's/^/    /'
    else
        tail -n 20 "$tmpdir/selftest.out" | sed 's/^/    | /'
        fail "the validator self-test failed"
    fi
    if (cd "$ws" && "$py" tools/hive-check.py all . >"$tmpdir/all.out" 2>&1); then
        tail -n 1 "$tmpdir/all.out" | sed 's/^/    /'
    else
        tail -n 20 "$tmpdir/all.out" | sed 's/^/    | /'
        fail "the workspace check failed"
    fi
fi

step "Summary"
info "$n_added added, $n_updated updated, $n_unchanged unchanged, $n_kept kept (modified locally), $n_removed removed, $n_created of your files created"

if [ -z "$old_version" ]; then
    step "Next steps"
    cat <<EOF
    1. cd "$ws"
    2. Edit AGENTS.md: replace every <placeholder>, delete what does not apply.
    3. Define your first domain: copy .hive/templates/domain-rules.md to artifacts/<domain>/RULES.md and edit it.
    4. Define your first contract type: copy .hive/pattern/contract-template.md to contracts/<type>/CONTRACT.md.
    5. Pre-register a contract: copy .hive/templates/contract-instance.yaml to contracts/<type>/instances/<id>.yaml,
       replace every "replace-me", run: $py tools/hive-check.py contract <file>
    6. Run it with an agent: paste a prompt from .hive/prompts/ (generic.md, claude-code.md, codex.md).
    7. Check everything: $py tools/hive-check.py all .
    Read .hive/pattern/adoption-playbook.md for the full walkthrough. Update later with: sh .hive/update.sh
EOF
fi
