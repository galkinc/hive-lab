#!/usr/bin/env python3
"""Scripted executor A (Python). A deterministic stand-in for an agent: it follows the Hive protocol.

Usage: python3 executor-a.py <workspace> [--faulty]
--faulty is the control: it misroutes one lot but still reports full success.
"""

import os
import re
import shutil
import subprocess
import sys

ws = os.path.abspath(sys.argv[1])
faulty = "--faulty" in sys.argv
agent = "executor-c-faulty" if faulty else "executor-a"
cid = "sort-lots-001"
instance = f"contracts/sort-lots/instances/{cid}.yaml"
tools = os.path.join(ws, "tools")


def run(*args):
    result = subprocess.run([sys.executable, *args], cwd=ws, capture_output=True, text=True)
    if result.returncode != 0:
        sys.stdout.write(result.stdout + result.stderr)
        sys.exit(result.returncode)


run(os.path.join(tools, "hive-run.py"), "start", "--contract", cid, "--agent", agent, "--file", instance)

inbox = os.path.join(ws, "artifacts", "lots", "inbox")
accepted = rejected = 0
for lot in sorted(os.listdir(inbox)):
    unit = os.path.join(inbox, lot, "unit.md")
    with open(unit, encoding="utf-8") as handle:
        text = handle.read()
    head = text.split("---")[1]
    year = re.search(r"^harvest_year:\s*(\d{4})\s*$", head, re.M)
    dry = re.search(r"^dry:\s*(true|false)\s*$", head, re.M)
    accept = bool(year) and bool(dry) and dry.group(1) == "true"
    if faulty and lot == "lot-0005":
        accept = not accept  # the injected fault
    state = "accepted" if accept else "rejected"
    accepted += accept
    rejected += not accept
    target = os.path.join(ws, "artifacts", "lots", state, lot)
    shutil.move(os.path.join(inbox, lot), target)
    with open(os.path.join(target, "unit.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.replace("status: inbox", f"status: {state}", 1))
    if not accept:
        with open(os.path.join(target, "reason.md"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(f"# Why {lot} was rejected\n\nNo harvest year or the seed was not dry.\n")
    with open(os.path.join(target, "receipt.yaml"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(
            f"date: 2026-12-11\nref: {lot}\ncontract: {cid}\nagent: {agent}\n"
            f'notes: "routed by the acceptance rule"\nattached_artifacts:\n  unit: "./unit.md"\n'
            f'  evidence: "evidence/{cid}/report.md"\n'
        )

os.makedirs(os.path.join(ws, "evidence", cid), exist_ok=True)
total = accepted + rejected
with open(os.path.join(ws, "evidence", cid, "report.md"), "w", encoding="utf-8", newline="\n") as handle:
    handle.write(f"# Sort report\n\n## Results\n\n{total} of {total} lots routed by the acceptance rule "
                 f"({accepted} accepted, {rejected} rejected).\n")

with open(os.path.join(ws, instance), "a", encoding="utf-8", newline="\n") as handle:
    handle.write(
        "closeout:\n  verdict: CONFIRMED\n  dod:\n    - field: hypothesis\n"
        f'      observed: "{total} of {total} lots routed by the acceptance rule ({accepted} accepted, {rejected} rejected)"\n'
        '      delta_vs_expected: "0 misroutes reported vs 0 expected"\n'
        "      result: PASS\n"
        f'      evidence_citation: "evidence/{cid}/report.md#Results"\n'
        "      verified: true\n"
    )

run(os.path.join(tools, "hive-run.py"), "end", "--contract", cid, "--agent", agent, "--file", instance)
print(f"{agent}: done ({accepted} accepted, {rejected} rejected)")
