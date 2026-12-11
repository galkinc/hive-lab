#!/usr/bin/env python3
"""E5: does hive-check topology catch a status field that lies about the folder?

Method: build a synthetic domain of 240 units across four states, each unit with a `status` field equal to its
folder. Corrupt 20 units each in three ways (field edited, folder moved without updating the field, unit
copied into a second state). Also move 20 units that have NO status field by hand. Run `hive-check topology`
once and attribute every FAIL line to a unit. Measured: detections, false alarms, and the moves that carry no
field (which the guard cannot judge, because a hand move looks exactly like a legitimate transition).

What this does NOT measure: what state-as-field or state-as-folder costs in a large workspace (diff noise,
broken links, maintenance time). That trade-off is open (experiment log, Q3).

Run: python3 experiments/e5-field-folder-guard/run.py
"""

import os
import platform
import random
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))

from hivelib import selftest as fx  # noqa: E402

STATES = ["inbox", "accepted", "rejected", "done"]
RULES = """---
states: [inbox, accepted, rejected, done]
terminal: [rejected, done]
transitions: ["inbox -> accepted", "inbox -> rejected", "accepted -> done"]
receipt_required_in: [done]
---
# Rules
"""


def build(base, rng):
    ws = fx.make_workspace(os.path.join(base, "ws"))
    domain = os.path.join(ws, "artifacts", "intake")
    fx.write(os.path.join(domain, "RULES.md"), RULES)
    units = {}
    for number in range(240):
        name = f"unit-{number:04d}"
        state = STATES[number % 4]
        folder = os.path.join(domain, state, name)
        if number < 20:
            fx.write(os.path.join(folder, "notes.md"), f"# {name}\n")
            kind = "fieldless"
        else:
            fx.write(os.path.join(folder, "unit.md"), f"---\nstatus: {state}\n---\n# {name}\n")
            kind = "field"
        if state == "done":
            receipt = fx.base_receipt()
            receipt["ref"] = name
            receipt["attached_artifacts"] = {"unit": "./notes.md" if kind == "fieldless" else "./unit.md"}
            fx.write(os.path.join(folder, "receipt.yaml"), fx.to_yaml(receipt))
        units[name] = {"state": state, "kind": kind}
    return ws, domain, units


def main():
    rng = random.Random(2026)
    started = time.time()
    with tempfile.TemporaryDirectory(prefix="hive-e5-") as td:
        ws, domain, units = build(td, rng)
        movable = [n for n, u in units.items() if u["kind"] == "field" and u["state"] != "done"]
        rng.shuffle(movable)
        fieldless = [n for n, u in units.items() if u["kind"] == "fieldless" and u["state"] != "done"]
        rng.shuffle(fieldless)
        plan = {"field-edited": movable[:20], "moved-field-stale": movable[20:40], "copied-to-second-state": movable[40:60],
                "moved-by-hand-no-field": fieldless[:10]}
        corrupted = {}
        for name in plan["field-edited"]:
            state = units[name]["state"]
            other = [s for s in STATES if s != state][rng.randrange(3)]
            path = os.path.join(domain, state, name, "unit.md")
            fx.write(path, f"---\nstatus: {other}\n---\n# {name}\n")
            corrupted[name] = "field-edited"
        for name in plan["moved-field-stale"]:
            state = units[name]["state"]
            other = [s for s in STATES[:3] if s != state][rng.randrange(2)]
            shutil.move(os.path.join(domain, state, name), os.path.join(domain, other, name))
            corrupted[name] = "moved-field-stale"
        for name in plan["copied-to-second-state"]:
            state = units[name]["state"]
            other = [s for s in STATES[:3] if s != state][rng.randrange(2)]
            shutil.copytree(os.path.join(domain, state, name), os.path.join(domain, other, name))
            corrupted[name] = "copied-to-second-state"
        for name in plan["moved-by-hand-no-field"]:
            state = units[name]["state"]
            other = [s for s in STATES[:3] if s != state][rng.randrange(2)]
            shutil.move(os.path.join(domain, state, name), os.path.join(domain, other, name))
            corrupted[name] = "moved-by-hand-no-field"

        scan_started = time.time()
        code, out = fx.run_cli(["topology", ws])
        scan_seconds = time.time() - scan_started
        flagged = set()
        for line in out.splitlines():
            if line.startswith("FAIL: "):
                for match in re.findall(r"unit-\d{4}", line):
                    flagged.add(match)

    detectable = [n for n, kind in corrupted.items() if kind != "moved-by-hand-no-field"]
    hand_moves = [n for n, kind in corrupted.items() if kind == "moved-by-hand-no-field"]
    results = {}
    for kind in ("field-edited", "moved-field-stale", "copied-to-second-state", "moved-by-hand-no-field"):
        members = [n for n, k in corrupted.items() if k == kind]
        results[kind] = (len(members), sum(1 for n in members if n in flagged))
    false_alarms = sorted(n for n in flagged if n not in corrupted)
    untouched = len(units) - len(corrupted)

    print("# E5 result: status field versus folder guard")
    print()
    print(f"- date: {time.strftime('%Y-%m-%d')}")
    print(f"- environment: Python {platform.python_version()} on {platform.system()} {platform.release()}")
    print("- command: `python3 experiments/e5-field-folder-guard/run.py`")
    print(f"- units: {len(units)} (20 without a status field, 220 with one); seed: 2026; `hive-check topology` took {scan_seconds:.2f} s")
    print()
    print("| Corruption | Units | Flagged by the guard |")
    print("| :-- | --: | --: |")
    for kind, (total, hit) in results.items():
        print(f"| {kind} | {total} | {hit} |")
    print()
    print(f"- false alarms on the {untouched} untouched units: {len(false_alarms)} {false_alarms[:5] if false_alarms else ''}")
    print(f"- corruptions the field can expose: {sum(results[k][1] for k in results if k != 'moved-by-hand-no-field')} "
          f"of {len(detectable)} detected")
    print(f"- hand moves of field-less units flagged: {results['moved-by-hand-no-field'][1]} of {len(hand_moves)} "
          "(by design: without a field or history, a hand move looks like a legitimate transition)")
    print()
    ok = (all(hit == total for k, (total, hit) in results.items() if k != "moved-by-hand-no-field")
          and not false_alarms and results["moved-by-hand-no-field"][1] == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
