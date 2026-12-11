#!/bin/sh
# test-leak-sweep.sh - proves leak-sweep.sh flags planted fixtures and passes a clean tree.
# Fixtures are assembled at run time from fragments, so this file never contains a real-looking secret.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
sweep="$here/leak-sweep.sh"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/hive-leak-test.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
pass=0
failed=0

expect() { # name expected_exit actual_exit
    if [ "$2" -eq "$3" ]; then
        pass=$((pass + 1))
        printf 'ok   %s\n' "$1"
    else
        failed=$((failed + 1))
        printf 'FAIL %s (expected exit %s, got %s)\n' "$1" "$2" "$3"
    fi
}

run_sweep() { # dir [extra args...]
    dir=$1
    shift
    status=0
    sh "$sweep" --root "$dir" "$@" >"$tmp/out" 2>&1 || status=$?
    return "$status"
}

fresh() {
    rm -rf "$tmp/tree"
    mkdir -p "$tmp/tree/docs"
    printf '# Clean file\nContact: someone@example.com, address 192.0.2.10.\n' >"$tmp/tree/docs/clean.md"
}

# 1. clean tree passes
fresh
status=0; run_sweep "$tmp/tree" || status=$?
expect "clean tree passes" 0 "$status"

# 2. each category is flagged
plant() { # name, content, expected category
    fresh
    printf '%s\n' "$2" >"$tmp/tree/docs/planted.md"
    status=0; run_sweep "$tmp/tree" || status=$?
    expect "$1 flagged (exit)" 1 "$status"
    if grep -q "LEAK \[$3\]" "$tmp/out"; then
        pass=$((pass + 1)); printf 'ok   %s category %s\n' "$1" "$3"
    else
        failed=$((failed + 1)); printf 'FAIL %s: category %s missing\n' "$1" "$3"; cat "$tmp/out"
    fi
}

plant "personal e-mail" "write to jane.doe""@gmail.com" email
plant "api token" "key = sk-""abcdefghijklmnopqrstuvwxyz0123" secret
plant "github token" "ghp_""abcdefghijklmnopqrstuvwxyz0123456789" secret
plant "private key" "-----BEGIN RSA ""PRIVATE KEY-----" private-key
plant "credential assignment" 'api_key = "abcdefghij''klmnopqrstuvwxyz"' credential-assignment
plant "windows user path" 'C:\Us''ers\someone\notes' user-path
plant "unix user path" "/ho""me/someone/notes" user-path
plant "ip address" "server at 10.20.30.""40" ip-address
plant "internal host" "connect to nas.home.""lan now" internal-host

# 3. file-name hygiene
fresh
mkdir -p "$tmp/tree/Bad Dir"
printf 'x\n' >"$tmp/tree/Bad Dir/snake_case.md"
status=0; run_sweep "$tmp/tree" || status=$?
expect "bad file names flagged" 1 "$status"

# 4. denylist from outside the tree
fresh
printf 'the secret-project-name appears here\n' >"$tmp/tree/docs/leaky.md"
printf '# private terms\nSecret-Project-Name\n\n' >"$tmp/denylist.txt"
status=0; run_sweep "$tmp/tree" --denylist "$tmp/denylist.txt" || status=$?
expect "denylist term flagged (case-insensitive)" 1 "$status"
fresh
status=0; run_sweep "$tmp/tree" --denylist "$tmp/denylist.txt" || status=$?
expect "denylist on clean tree passes" 0 "$status"

# 5. --history outside a git repository must not pretend to have scanned
fresh
status=0; run_sweep "$tmp/tree" --history || status=$?
expect "--history outside git is a usage error" 2 "$status"
if grep -q "not a git repository" "$tmp/out"; then
    pass=$((pass + 1)); printf 'ok   %s\n' "--history outside git says why"
else
    failed=$((failed + 1)); printf 'FAIL %s\n' "--history outside git says why"
fi

# 6. usage errors
status=0; sh "$sweep" --root "$tmp/does-not-exist" >/dev/null 2>&1 || status=$?
expect "missing root is a usage error" 2 "$status"

printf '\n%s passed, %s failed\n' "$pass" "$failed"
if [ "$failed" -eq 0 ]; then
    printf 'RESULT: PASS\n'
    exit 0
fi
printf 'RESULT: FAIL\n'
exit 1
