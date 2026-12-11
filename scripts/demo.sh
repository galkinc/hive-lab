#!/bin/sh
# demo.sh - a five-minute, real run: an agent says "done", the validator disagrees, then agrees.
#
# Usage: sh scripts/demo.sh [--markdown]
# It copies examples/seed-library to a temporary folder, installs the real tools there and drives them with the
# same commands an agent would run. Nothing in the repository is modified. --markdown wraps the output as the
# document docs/demo-5-minutes.md.
# Requires: POSIX sh and Python 3.9+.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
markdown=0
[ "${1:-}" != "--markdown" ] || markdown=1

py=""
for candidate in "${HIVE_PYTHON:-}" python3 python; do
    [ -n "$candidate" ] || continue
    if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        py=$candidate
        break
    fi
done
[ -n "$py" ] || { echo "Python 3.9+ not found; set HIVE_PYTHON" >&2; exit 2; }

work=$(mktemp -d "${TMPDIR:-/tmp}/hive-demo.XXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
cp -R "$here/examples/seed-library" "$work/seed-library"
mkdir -p "$work/seed-library/tools"
cp "$here/tools/hive-check.py" "$here/tools/hive-run.py" "$work/seed-library/tools/"
cp -R "$here/tools/hivelib" "$work/seed-library/tools/hivelib"
find "$work" -name __pycache__ -type d -prune -exec rm -rf {} +
cd "$work/seed-library"

id=2026-12-12-intake-triage-002
file=contracts/intake-triage/instances/$id.yaml

say() { printf '\n# %s\n' "$*"; }

run() { # show the command with python3 as the name, run it with the real interpreter, show its output
    printf '$ %s\n' "$*"
    shown=$1
    [ "$shown" != "python3" ] || shown=$py
    shift
    status=0
    "$shown" "$@" 2>&1 | sed 's/^/  /' || true
}

runfilter() { # like run, but keep only lines matching a pattern
    pattern=$1
    shift
    printf '$ %s\n' "$*"
    shown=$1
    [ "$shown" != "python3" ] || shown=$py
    shift
    "$shown" "$@" 2>&1 | grep -E "$pattern" | sed 's/^/  /' || true
}

if [ "$markdown" -eq 1 ]; then
    cat <<'EOF'
# Demo: an agent says "done" and the validator disagrees

This transcript is real output from `sh scripts/demo.sh --markdown`, captured on the date in the file history.
The data is the fictional seed-library example. Lines starting with `$` are commands an agent (or you) would run;
lines starting with `#` are narration. The claim time inside the "already in process" message is the moment the demo
ran. Re-run the demo yourself with `sh scripts/demo.sh`.

```text
EOF
fi

say "A contract is pre-registered as ready: hypothesis, threshold, stop rule, evidence path and budget are fixed before the run."
cat >"$file" <<EOF
id: $id
type: intake-triage
status: ready
claimed_by: null
claimed_at: null
error: null
human_review_required: false
input:
  lots: "artifacts/seed-donations/inbox"
output:
  report: "evidence/$id/report.md"
proposal:
  hypothesis: "A dry-run triage of the 2 lots still in the inbox matches the librarian's hand sort"
  expected_delta:
    mismatches: 0
    basis: "the librarian's hand sort of 2026-12-11, 2 of 2 lots"
  threshold: "0 lots that differ from the hand sort"
  falsification_condition: "any lot is classified differently from the hand sort"
  stop_rule:
    - "a lot's unit.md cannot be read -> stop and close out as TRUNCATED"
  evidence_paths:
    - "evidence/$id/report.md"
  budget:
    agent_hours: 0.25
    human_minutes: 0
EOF
run python3 tools/hive-check.py contract "$file"

say "agent-a claims it. The claim takes a lock and records who holds the contract."
run python3 tools/hive-run.py start --contract "$id" --agent agent-a --file "$file"

say "agent-b tries to claim the same contract. One contract has one writer."
run python3 tools/hive-run.py start --contract "$id" --agent agent-b

say "agent-a announces it is done, but has written no close-out. hive-run end validates the would-be file first."
run python3 tools/hive-run.py end --contract "$id" --agent agent-a --file "$file"

say "agent-a adds a close-out that claims PASS and cites a report it never wrote."
cat >>"$file" <<EOF
closeout:
  verdict: CONFIRMED
  dod:
    - field: hypothesis
      observed: "2 of 2 lots classified like the hand sort"
      delta_vs_expected: "0 mismatches observed vs 0 expected"
      result: PASS
      evidence_citation: "evidence/$id/report.md:7"
      verified: true
EOF
run python3 tools/hive-run.py end --contract "$id" --agent agent-a --file "$file"

say "agent-a writes a three-line report but still cites line 7."
mkdir -p "evidence/$id"
printf '# Dry-run triage (fictional)\n\n## Results\n\n2 of 2 lots classified like the hand sort.\n' >"evidence/$id/report.md"
run python3 tools/hive-run.py end --contract "$id" --agent agent-a --file "$file"

say "agent-a fixes the citation to the line that holds the claim, and ends the contract."
sed "s|report.md:7|report.md:5|" "$file" >"$file.tmp" && mv "$file.tmp" "$file"
run python3 tools/hive-run.py end --contract "$id" --agent agent-a --file "$file"

say "The whole workspace passes: contracts, receipts, topology, trust, claims and the merge brief."
run python3 tools/hive-check.py all .

say "Break it on purpose: a lot's status field says inbox while its folder says accepted."
sed "s/^status: accepted/status: inbox/" artifacts/seed-donations/accepted/lot-0101/unit.md >unit.tmp
cp artifacts/seed-donations/accepted/lot-0101/unit.md unit.good
mv unit.tmp artifacts/seed-donations/accepted/lot-0101/unit.md
runfilter 'FAIL|RESULT' python3 tools/hive-check.py all .
mv unit.good artifacts/seed-donations/accepted/lot-0101/unit.md

say "A flagged contract needs its brief. Remove it and the gate closes."
mv reviews/2026-12-04-label-rule-change-001.md brief.hold
runfilter 'FAIL|RESULT' python3 tools/hive-check.py all .
mv brief.hold reviews/2026-12-04-label-rule-change-001.md

say "Staleness is a comparison, not a judgement. Look at the knowledge documents as they will be in 2040."
runfilter 'stale|tier|RESULT' python3 tools/hive-check.py trust knowledge --now 2040-01-01T00:00:00Z

say "Back to normal."
runfilter 'RESULT' python3 tools/hive-check.py all .

if [ "$markdown" -eq 1 ]; then
    printf '```\n\n'
    cat <<'EOF'
## What the transcript shows

- The proposal was fixed before the run; the close-out is checked against it.
- A second claimant is refused by the lock, not by politeness.
- "Done" without evidence is refused; "done" with a citation that does not resolve is refused; a citation that
  resolves is accepted.
- A field that disagrees with its folder, a missing merge brief and an expired fact each fail with a message that
  names the problem.

## What it does not show

- That the cited line really supports the claim. The script checks that the place exists; whether it states the
  claim is a reviewer's job. Experiment E3 (control) shows an executor that misroutes a lot and still passes the
  checks.
- A real agent. The commands are typed by a script, exactly as an agent would run them.
EOF
fi
