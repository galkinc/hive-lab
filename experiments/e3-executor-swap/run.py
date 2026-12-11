#!/usr/bin/env python3
"""E3 (PROXY): can two executors that share no code run the same contract under the same protocol?

This is a proxy, not a test of real agent harnesses. The two "executors" are deterministic scripts (one
Python, one POSIX shell + awk) that follow the Hive protocol: claim with hive-run, do the work, write
receipts, add a close-out, end with hive-run. A third, faulty executor is a control: it misroutes one lot
but reports full success, to show what the validator can and cannot catch.

Run: python3 experiments/e3-executor-swap/run.py        (needs `sh` on PATH)
"""

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools"))

from hivelib import selftest as fx  # noqa: E402

# lot number -> (harvest_year or None, dry)
LOTS = {
    1: (2025, True), 2: (2025, True), 3: (2024, True), 4: (None, True), 5: (2025, False), 6: (2023, True),
    7: (None, False), 8: (2025, True), 9: (2024, True), 10: (2025, False), 11: (2025, True), 12: (2022, True),
}
CID = "sort-lots-001"


def expected_state(number):
    year, dry = LOTS[number]
    return "accepted" if year is not None and dry else "rejected"


def build(base):
    ws = fx.make_workspace(os.path.join(base, "ws"))
    os.remove(os.path.join(ws, "contracts", "demo", "CONTRACT.md"))
    os.rmdir(os.path.join(ws, "contracts", "demo"))
    fx.write(os.path.join(ws, "contracts", "sort-lots", "CONTRACT.md"), "# CONTRACT: sort-lots\n\nRoute lots by the acceptance rule.\n")
    contract = fx.base_contract("ready")
    contract.update(id=CID, type="sort-lots", input={"lots": "artifacts/lots/inbox"}, output={"report": f"evidence/{CID}/report.md"})
    contract["proposal"].update(
        hypothesis="An executor routes all 12 lots by the acceptance rule with 0 misroutes",
        evidence_paths=[f"evidence/{CID}/report.md"],
    )
    fx.write(os.path.join(ws, "contracts", "sort-lots", "instances", f"{CID}.yaml"), fx.to_yaml(contract))
    fx.write(os.path.join(ws, "artifacts", "lots", "RULES.md"),
             "---\nstates: [inbox, accepted, rejected]\nterminal: [accepted, rejected]\n"
             'transitions: ["inbox -> accepted", "inbox -> rejected"]\nreceipt_required_in: [accepted, rejected]\n---\n# Rules\n')
    for number, (year, dry) in LOTS.items():
        head = ["---", "status: inbox", f'species: "Fictional species {number}"']
        if year is not None:
            head.append(f"harvest_year: {year}")
        head += [f"dry: {'true' if dry else 'false'}", "---", f"# Lot {number:04d}", ""]
        fx.write(os.path.join(ws, "artifacts", "lots", "inbox", f"lot-{number:04d}", "unit.md"), "\n".join(head))
    shutil.copytree(os.path.join(REPO, "tools"), os.path.join(ws, "tools"),
                    ignore=shutil.ignore_patterns("tests", "__pycache__"))
    return ws


def snapshot(ws):
    """(lot -> state) and normalised receipts, to compare executors."""
    states, receipts = {}, {}
    for state in ("inbox", "accepted", "rejected"):
        folder = os.path.join(ws, "artifacts", "lots", state)
        if not os.path.isdir(folder):
            continue
        for lot in sorted(os.listdir(folder)):
            states[lot] = state
            path = os.path.join(folder, lot, "receipt.yaml")
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as handle:
                    receipts[lot] = [l for l in handle.read().splitlines() if not l.startswith("agent:")]
    return states, receipts


def run_executor(label, command, base):
    ws = build(base)
    started = time.time()
    result = subprocess.run(command(ws), capture_output=True, text=True)
    seconds = time.time() - started
    check_code, check_out = fx.run_cli(["all", ws])
    states, receipts = snapshot(ws)
    misroutes = sorted(lot for lot, state in states.items() if state != expected_state(int(lot.split("-")[1])))
    with open(os.path.join(ws, "contracts", "sort-lots", "instances", f"{CID}.yaml"), encoding="utf-8") as handle:
        final = handle.read()
    return {
        "label": label, "exit": result.returncode, "seconds": seconds, "check_code": check_code,
        "check_last": check_out.strip().splitlines()[-1], "states": states, "receipts": receipts,
        "misroutes": misroutes, "final_status": [l for l in final.splitlines() if l.startswith("status:")][0],
        "stdout": result.stdout.strip() + result.stderr.strip(),
    }


def main():
    sh = shutil.which("sh")
    if not sh:
        print("E3 needs `sh` on PATH (on Windows, run from Git Bash).")
        return 2
    py_for_sh = sys.executable.replace("\\", "/")
    results = []
    with tempfile.TemporaryDirectory(prefix="hive-e3-") as td:
        results.append(run_executor("A: Python", lambda ws: [sys.executable, os.path.join(HERE, "executor-a.py"), ws],
                                    os.path.join(td, "a")))
        results.append(run_executor("B: sh + awk", lambda ws: [sh, os.path.join(HERE, "executor-b.sh").replace("\\", "/"),
                                                                ws.replace("\\", "/"), py_for_sh], os.path.join(td, "b")))
        results.append(run_executor("C: faulty control", lambda ws: [sys.executable, os.path.join(HERE, "executor-a.py"), ws, "--faulty"],
                                    os.path.join(td, "c")))
    a, b, c = results
    print("# E3 result: executor swap (PROXY)")
    print()
    print(f"- date: {time.strftime('%Y-%m-%d')}")
    print(f"- environment: Python {platform.python_version()} on {platform.system()} {platform.release()}; sh: {sh}")
    print("- command: `python3 experiments/e3-executor-swap/run.py`")
    print("- scope: deterministic scripts stand in for agents. This says nothing about LLM harnesses.")
    print()
    print("## Runs")
    print()
    print("| Executor | exit | final status | hive-check all | misroutes vs ground truth | seconds |")
    print("| :-- | --: | :-- | :-- | :-- | --: |")
    for r in results:
        mis = ", ".join(r["misroutes"]) if r["misroutes"] else "none"
        print(f"| {r['label']} | {r['exit']} | `{r['final_status']}` | {r['check_last']} | {mis} | {r['seconds']:.2f} |")
    print()
    same_states = a["states"] == b["states"]
    same_receipts = a["receipts"] == b["receipts"]
    print("## A versus B")
    print()
    print(f"- identical final state of all 12 lots: {same_states}")
    print(f"- identical receipts (ignoring the agent field): {same_receipts}")
    print("- code shared between the executors: none (a Python script and a shell script); both used the unchanged tools/")
    print()
    print("## Control C: what the validator does not catch")
    print()
    print(f"- executor C misrouted {', '.join(c['misroutes'])} and still reported {c['final_status']} with a well-formed, "
          f"citable close-out")
    print(f"- `hive-check all` said: {c['check_last']}")
    print("- the independent comparison against the ground truth found the misroute. The check decides computability;")
    print("  whether a claim is TRUE is reviewer-tier (a person, or a different agent re-checking against the evidence).")
    print()
    ok = (a["exit"] == 0 and b["exit"] == 0 and a["check_code"] == 0 and b["check_code"] == 0 and not a["misroutes"]
          and not b["misroutes"] and same_states and same_receipts and c["check_code"] == 0 and c["misroutes"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
