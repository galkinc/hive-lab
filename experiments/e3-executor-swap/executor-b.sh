#!/bin/sh
# Scripted executor B (POSIX sh + awk). A deterministic stand-in for an agent that shares no code with executor A.
# Usage: sh executor-b.sh <workspace> <python>
set -eu

ws=$1
py=$2
agent="executor-b"
cid="sort-lots-001"
instance="contracts/sort-lots/instances/$cid.yaml"
cd "$ws"

"$py" tools/hive-run.py start --contract "$cid" --agent "$agent" --file "$instance"

accepted=0
rejected=0
for dir in artifacts/lots/inbox/lot-*; do
    lot=$(basename "$dir")
    head=$(awk 'BEGIN{n=0} /^---$/{n++; next} n==1{print}' "$dir/unit.md")
    year=$(printf '%s\n' "$head" | grep -c '^harvest_year: [0-9][0-9][0-9][0-9]$' || true)
    dry=$(printf '%s\n' "$head" | grep -c '^dry: true$' || true)
    if [ "$year" -ge 1 ] && [ "$dry" -ge 1 ]; then state=accepted; accepted=$((accepted + 1)); else state=rejected; rejected=$((rejected + 1)); fi
    target="artifacts/lots/$state/$lot"
    mkdir -p "artifacts/lots/$state"
    mv "$dir" "$target"
    sed "s/^status: inbox\$/status: $state/" "$target/unit.md" >"$target/unit.md.tmp"
    mv "$target/unit.md.tmp" "$target/unit.md"
    if [ "$state" = rejected ]; then
        printf '# Why %s was rejected\n\nNo harvest year or the seed was not dry.\n' "$lot" >"$target/reason.md"
    fi
    {
        printf 'date: 2026-12-11\nref: %s\ncontract: %s\nagent: %s\n' "$lot" "$cid" "$agent"
        printf 'notes: "routed by the acceptance rule"\nattached_artifacts:\n  unit: "./unit.md"\n'
        printf '  evidence: "evidence/%s/report.md"\n' "$cid"
    } >"$target/receipt.yaml"
done

total=$((accepted + rejected))
mkdir -p "evidence/$cid"
printf '# Sort report\n\n## Results\n\n%s of %s lots routed by the acceptance rule (%s accepted, %s rejected).\n' \
    "$total" "$total" "$accepted" "$rejected" >"evidence/$cid/report.md"

{
    printf 'closeout:\n  verdict: CONFIRMED\n  dod:\n    - field: hypothesis\n'
    printf '      observed: "%s of %s lots routed by the acceptance rule (%s accepted, %s rejected)"\n' "$total" "$total" "$accepted" "$rejected"
    printf '      delta_vs_expected: "0 misroutes reported vs 0 expected"\n      result: PASS\n'
    printf '      evidence_citation: "evidence/%s/report.md#Results"\n      verified: true\n' "$cid"
} >>"$instance"

"$py" tools/hive-run.py end --contract "$cid" --agent "$agent" --file "$instance"
echo "$agent: done ($accepted accepted, $rejected rejected)"
