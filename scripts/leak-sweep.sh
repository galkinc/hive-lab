#!/bin/sh
# leak-sweep.sh - scan a tree (and optionally its git history) for things that must never be published.
#
# Checks: e-mail addresses, credential-shaped tokens, private key headers, absolute user paths,
# IP addresses, internal-looking host names, file-name hygiene (kebab-case ASCII), and an optional
# private denylist of terms. The denylist is read from a file OUTSIDE the repository
# (HIVE_LEAK_DENYLIST or --denylist) and is never committed.
#
# Usage: scripts/leak-sweep.sh [--root DIR] [--denylist FILE] [--history] [--help]
# Exit:  0 clean, 1 findings, 2 usage error. The last output line is RESULT: PASS|FAIL.
set -eu

root="."
denylist="${HIVE_LEAK_DENYLIST:-}"
history=0
findings=0
work=""

usage() {
    sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
}

die() {
    printf 'ERROR: %s\n' "$*" >&2
    printf 'RESULT: FAIL\n'
    exit 2
}

cleanup() {
    [ -z "$work" ] || rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM

while [ "$#" -gt 0 ]; do
    case "$1" in
        --root) [ "$#" -ge 2 ] || die "--root needs a value"; root=$2; shift 2 ;;
        --denylist) [ "$#" -ge 2 ] || die "--denylist needs a value"; denylist=$2; shift 2 ;;
        --history) history=1; shift ;;
        --help|-h) usage; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done

[ -d "$root" ] || die "not a directory: $root"
if [ -n "$denylist" ] && [ ! -f "$denylist" ]; then
    die "denylist file not found: $denylist"
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/hive-leak.XXXXXX")
errfile="$work/grep.err"   # anything grep or git print to stderr is a scan error, never "no findings"
: >"$errfile"
if [ "$history" -eq 1 ] && ! git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then
    die "--history was requested but $root is not a git repository, so nothing could be scanned"
fi

# Normalised denylist: strip comments and blank lines (a blank pattern would match everything).
terms="$work/terms"
: >"$terms"
if [ -n "$denylist" ]; then
    sed -e 's/#.*//' -e 's/[[:space:]]*$//' -e '/^$/d' "$denylist" >"$terms"
fi

# List of files to scan, relative to root.
files="$work/files"
(cd "$root" && find . -type f \
    -not -path './.git/*' -not -path '*/__pycache__/*' -not -path './tmp/*' -not -path './.venv/*' \
    | sed 's|^\./||' | sort) >"$files"

report() {
    category=$1
    shift
    # remaining lines on stdin are "location:excerpt"
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        excerpt=$(printf '%s' "$line" | cut -c1-140)
        printf 'LEAK [%s] %s\n' "$category" "$excerpt"
        findings=$((findings + 1))
    done
}

# Run a regex over every file; print "path:line:text".
scan_files() {
    pattern=$1
    (cd "$root" && tr '\n' '\0' <"$files" | xargs -0 grep -IHnE -e "$pattern" 2>>"$errfile") || true
}

scan_history() {
    pattern=$1
    if [ "$history" -eq 1 ] && git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then
        git -C "$root" log --all -p --format= 2>>"$errfile" | grep -nE -e "$pattern" 2>>"$errfile" | sed 's/^/history:/' || true
    fi
}

check_pattern() {
    category=$1
    pattern=$2
    allow=${3:-}
    {
        scan_files "$pattern"
        scan_history "$pattern"
    } >"$work/hits"
    if [ -n "$allow" ]; then
        grep -vE -e "$allow" "$work/hits" >"$work/hits2" || true
        mv "$work/hits2" "$work/hits"
    fi
    report "$category" <"$work/hits"
}

# 1. e-mail addresses (fictional example domains and GitHub noreply addresses are allowed).
check_pattern email '[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}' \
    '@example\.(com|org|net|test)|@users\.noreply\.github\.com'

# 2. credential-shaped tokens and key material.
check_pattern secret 'sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|gho_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|glpat-[A-Za-z0-9_-]{20}'
check_pattern private-key '-----BEGIN [A-Z ]*PRIVATE KEY-----'
check_pattern credential-assignment '(api[_-]?key|secret|token|passw(or)?d)[A-Za-z_]*[[:space:]]*[:=][[:space:]]*["'"'"'][A-Za-z0-9/+_-]{16,}["'"'"']'

# 3. absolute user paths.
check_pattern user-path '[A-Za-z]:\\Users\\|/home/[a-z][a-z0-9_-]*/|/Users/[A-Za-z][A-Za-z0-9_-]*/'

# 4. IP addresses (loopback, unspecified and documentation ranges are allowed).
check_pattern ip-address '(^|[^0-9.])([0-9]{1,3}\.){3}[0-9]{1,3}($|[^0-9.])' \
    '(^|[^0-9.])(127\.0\.0\.1|0\.0\.0\.0|192\.0\.2\.[0-9]+|198\.51\.100\.[0-9]+|203\.0\.113\.[0-9]+)($|[^0-9.])'

# 5. internal-looking host names.
check_pattern internal-host '[A-Za-z0-9-]+\.(local|lan|internal|corp|intranet|home\.arpa)([^A-Za-z0-9-]|$)'

# 6. private denylist (case-insensitive fixed strings), content and file names.
if [ -s "$terms" ]; then
    {
        (cd "$root" && tr '\n' '\0' <"$files" | xargs -0 grep -IHniF -f "$terms" 2>>"$errfile") || true
        if [ "$history" -eq 1 ] && git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then
            git -C "$root" log --all -p --format= 2>>"$errfile" | grep -niF -f "$terms" 2>>"$errfile" | sed 's/^/history:/' || true
            git -C "$root" log --all --format='%an %ae %cn %ce%n%s%n%b' 2>>"$errfile" | grep -niF -f "$terms" 2>>"$errfile" | sed 's/^/commit-metadata:/' || true
        fi
    } >"$work/hits"
    report denylist-content <"$work/hits"
    { grep -iF -f "$terms" "$files" | sed 's/^/path:/'; } >"$work/hits" || true
    report denylist-path <"$work/hits"
fi

# 7. file-name hygiene: lowercase ASCII kebab-case; a few conventional upper-case names are allowed.
awk '
{
    n = split($0, parts, "/")
    base = parts[n]
    ok = 1
    for (i = 1; i <= n; i++) {
        p = parts[i]
        if (p == "README.md" || p == "LICENSE" || p == "CHANGELOG.md" || p == "VERSION" || p == "AGENTS.md" ||
            p == "CONTRACT.md" || p == "RULES.md" || p == "__init__.py") continue
        if (p !~ /^[.]?[a-z0-9][a-z0-9.-]*$/) ok = 0
    }
    if (!ok) print "path:" $0
}' "$files" >"$work/hits"
report file-name <"$work/hits"

if [ -s "$errfile" ]; then
    printf 'ERROR: the scan itself reported errors, so a clean result cannot be trusted:\n' >&2
    sed 's/^/    /' "$errfile" | head -n 10 >&2
    printf 'RESULT: FAIL\n'
    exit 2
fi

if [ "$findings" -eq 0 ]; then
    printf 'OK: no findings in %s files%s\n' "$(wc -l <"$files" | tr -d ' ')" \
        "$([ "$history" -eq 1 ] && printf ' and git history' || true)"
    printf 'RESULT: PASS\n'
    exit 0
fi
printf '%s finding(s)\n' "$findings"
printf 'RESULT: FAIL\n'
exit 1
