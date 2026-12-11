#!/bin/sh
# update.sh - bring a Hive workspace up to the latest tagged hive-lab release.
#
# Usage: sh .hive/update.sh [options]          (from a workspace created by setup.sh)
#
# It finds the newest release tag (vMAJOR.MINOR.PATCH) with plain git, fetches that release into a temporary
# folder, and runs that release's own setup.sh on your workspace. The result:
#   * migrations newer than your workspace's schema run first
#   * managed files (tools/, .hive/) you did not modify are replaced
#   * a managed file you modified is left alone; if the release changed it too, the release version is written
#     next to it as <file>.hive-new
#   * your own files (AGENTS.md, RULES.md, contracts, artifacts, knowledge, ...) are never touched
#   * it prints what changed and the changelog entries since your version
#
# Safe to re-run: when nothing changed it says so and changes nothing.
#
# Trust: an update downloads a release and RUNS that release's setup.sh and migrations with your rights. Update only
# from a source you trust (the URL is in .hive/source; it never stores credentials) and consider pinning a release
# with --to. Git tags can be moved by whoever controls the source.
#
# Options:
#   --check            only report whether a newer release exists (exit 0 up to date, 10 update available)
#   --dry-run          show what would change, change nothing
#   --to vX.Y.Z        install this release instead of the newest (downgrades are refused)
#   --workspace DIR    the workspace to update (default: the one this script belongs to)
#   --help             show this text
#
# Environment: HIVE_REPO_URL overrides the update source recorded in .hive/source.
# Requires: git, POSIX sh, Python 3.9+.
set -eu

# Run from a private copy so that replacing .hive/update.sh during the update cannot disturb this process.
# The copy is told where the original lived through its first two arguments (--hive-reexec <dir>), not through the
# environment, so a stray environment variable can never make this script delete the original.
if [ "${1:-}" != "--hive-reexec" ]; then
    original=$0
    case "$original" in
        /*) original_dir=$(dirname "$original") ;;
        *) original_dir=$(cd "$(dirname "$original")" && pwd) ;;
    esac
    copy=$(mktemp "${TMPDIR:-/tmp}/hive-update.XXXXXX")
    cp "$original" "$copy"
    exec sh "$copy" --hive-reexec "$original_dir" "$@"
fi
hive_home=$2
shift 2
cleanup_self=0
case "$(basename "$0")" in
    hive-update.*) cleanup_self=1 ;;   # only ever delete our own temporary copy
esac
trap '[ "$cleanup_self" -eq 0 ] || rm -f "$0" 2>/dev/null || true; [ -z "${tmpdir:-}" ] || rm -rf "$tmpdir"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM

check_only=0
dry_run=0
pin=""
ws=""
tmpdir=""

usage() {
    sed -n '2,/^set -eu/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
}

step() { printf '\n==> %s\n' "$1"; }
info() { printf '    %s\n' "$1"; }
fail() { printf 'error: %s\n' "$*" >&2; exit 1; }

while [ "$#" -gt 0 ]; do
    case "$1" in
        --check) check_only=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        --to) [ "$#" -ge 2 ] || fail "--to needs a tag such as v1.0.1"; pin=$2; shift 2 ;;
        --workspace) [ "$#" -ge 2 ] || fail "--workspace needs a directory"; ws=$2; shift 2 ;;
        --help|-h) usage; exit 0 ;;
        *) fail "unknown option: $1 (try --help)" ;;
    esac
done

if [ -z "$ws" ]; then
    # .hive/update.sh -> the workspace is the parent of .hive
    ws=$(cd "$hive_home/.." 2>/dev/null && pwd) || ws=$(pwd)
fi
ws=$(cd "$ws" 2>/dev/null && pwd) || fail "workspace not found: $ws"
[ -f "$ws/.hive/version" ] || fail "$ws is not a Hive workspace (no .hive/version). Run scripts/setup.sh first."
command -v git >/dev/null 2>&1 || fail "git is required"

installed=$(tr -d ' \r\n' <"$ws/.hive/version")
url=${HIVE_REPO_URL:-}
[ -n "$url" ] || url=$(cat "$ws/.hive/source" 2>/dev/null || true)
[ -n "$url" ] || url="https://github.com/galkinc/hive-lab.git"
case "$url" in
    -*|*::*) fail "unsupported update source: ${url%%::*}:: (a URL may not start with - or use a remote helper)" ;;
esac
shown_url=$(printf '%s' "$url" | sed 's|^\([A-Za-z][A-Za-z0-9+.-]*://\)[^/@]*@|\1|')

# Numeric sort key for vMAJOR.MINOR.PATCH, portable (no sort -V).
semver_key() {
    printf '%s' "$1" | sed 's/^v//' | awk -F. '{ printf "%06d%06d%06d", $1, $2, $3 }'
}

step "Looking for releases"
info "workspace: $ws (installed: $installed)"
info "source:    $shown_url"
if [ -n "$pin" ]; then
    case "$pin" in v[0-9]*.[0-9]*.[0-9]*) ;; *) fail "--to must look like v1.2.3, got $pin" ;; esac
    tag=$pin
else
    tags=$(git ls-remote --tags --refs -- "$url" 2>/dev/null | sed 's|.*refs/tags/||' \
        | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' || true)
    [ -n "$tags" ] || fail "no release tags (vMAJOR.MINOR.PATCH) found at $shown_url. Is the source reachable?"
    tag=$(printf '%s\n' "$tags" | while read -r t; do printf '%s %s\n' "$(semver_key "$t")" "$t"; done \
        | sort | tail -n 1 | cut -d' ' -f2)
fi
target=${tag#v}
info "target:    $tag"

if [ "$(semver_key "$target")" -lt "$(semver_key "$installed")" ]; then
    if [ -n "$pin" ]; then
        fail "downgrades are not supported ($installed is installed, $tag was requested)"
    fi
    info "the installed version ($installed) is newer than the newest release ($target); nothing to do"
    exit 0
fi

if [ "$check_only" -eq 1 ]; then
    if [ "$target" = "$installed" ]; then
        info "up to date at $installed"
        exit 0
    fi
    info "update available: $installed -> $target (run: sh .hive/update.sh)"
    exit 10
fi

step "Fetching $tag"
tmpdir=$(mktemp -d "${TMPDIR:-/tmp}/hive-update-src.XXXXXX")
git clone --quiet --depth 1 --branch "$tag" -- "$url" "$tmpdir/src" >/dev/null 2>&1 \
    || fail "could not fetch tag $tag from $shown_url"
fetched=$(tr -d ' \r\n' <"$tmpdir/src/VERSION" 2>/dev/null || true)
[ "$fetched" = "$target" ] || fail "tag $tag contains VERSION '$fetched'; a release tag must match its VERSION file"
[ -f "$tmpdir/src/scripts/setup.sh" ] || fail "tag $tag has no scripts/setup.sh"

if [ "$target" = "$installed" ]; then
    step "Already at $installed: re-applying to repair anything missing or outdated"
else
    step "Updating $installed -> $target"
fi

setup_args=""
[ "$dry_run" -eq 0 ] || setup_args="--dry-run"
# shellcheck disable=SC2086
HIVE_SOURCE_URL="$url" sh "$tmpdir/src/scripts/setup.sh" $setup_args "$ws" || fail "the release's setup.sh failed; see the output above"

if [ "$target" != "$installed" ] && [ -f "$tmpdir/src/CHANGELOG.md" ]; then
    step "What changed since $installed (from CHANGELOG.md)"
    awk -v stop="## [$installed]" '
        /^## \[/ { if (index($0, stop) == 1) exit; show = 1 }
        show { print "    " $0 }
    ' "$tmpdir/src/CHANGELOG.md"
fi

if [ "$dry_run" -eq 1 ]; then
    printf '\nDry run: nothing was changed.\n'
elif find "$ws" -name '*.hive-new' -not -path '*/.git/*' 2>/dev/null | grep -q .; then
    printf '\nReview these files, merge what you want, then delete them:\n'
    find "$ws" -name '*.hive-new' -not -path '*/.git/*' | sed "s|^$ws/|    |"
fi
