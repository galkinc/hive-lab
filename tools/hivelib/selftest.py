"""Built-in fixture suite for hive-check: valid and invalid cases for every check.

Every case builds its own files in a temporary workspace and asserts the expected exit code, so the
suite runs from the tools directory alone. `hive-check selftest --report` prints one line per case.
Experiment E1 reuses these builders for its mutation run.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import math
import os
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import cli

# ----------------------------------------------------------------------------------------------
# A tiny writer for the YAML subset (used only to build fixtures)
# ----------------------------------------------------------------------------------------------


def _scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isnan(value):
            return ".nan"
        if math.isinf(value):
            return ".inf" if value > 0 else "-.inf"
        return repr(value)
    if isinstance(value, int):
        return str(value)
    return json.dumps(str(value), ensure_ascii=True)


def dump_yaml(value: Any, indent: int = 0) -> List[str]:
    pad = " " * indent
    lines: List[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, dict) and item:
                lines.append(f"{pad}{key}:")
                lines.extend(dump_yaml(item, indent + 2))
            elif isinstance(item, list) and item:
                lines.append(f"{pad}{key}:")
                lines.extend(dump_yaml(item, indent + 2))
            elif isinstance(item, dict):
                lines.append(f"{pad}{key}: {{}}")
            elif isinstance(item, list):
                lines.append(f"{pad}{key}: []")
            else:
                lines.append(f"{pad}{key}: {_scalar(item)}")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict) and item:
                sub = dump_yaml(item, indent + 2)
                lines.append(f"{pad}- {sub[0].lstrip()}")
                lines.extend(sub[1:])
            elif isinstance(item, dict):
                lines.append(f"{pad}- {{}}")
            elif isinstance(item, list) and not item:
                lines.append(f"{pad}- []")
            elif isinstance(item, list):
                lines.append(f"{pad}-")
                lines.extend(dump_yaml(item, indent + 2))
            else:
                lines.append(f"{pad}- {_scalar(item)}")
    return lines


def to_yaml(data: Any) -> str:
    return "\n".join(dump_yaml(data)) + "\n"


# ----------------------------------------------------------------------------------------------
# Fixture builders
# ----------------------------------------------------------------------------------------------

CLAIMED_AT = "2026-12-02T10:00:00Z"


def base_contract(status: str = "ready") -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": "demo-001",
        "type": "demo",
        "status": "ready",
        "claimed_by": None,
        "claimed_at": None,
        "error": None,
        "human_review_required": False,
        "input": {"items": "artifacts/demo/inbox"},
        "output": {"report": "evidence/result.md"},
        "proposal": {
            "hypothesis": "A scripted intake sorts 10 sample items with 0 misroutes",
            "expected_delta": {"misroutes": 0, "basis": "a prior hand-sorted run of the same 10 items"},
            "threshold": "0 misrouted items out of 10",
            "falsification_condition": "any item lands in the wrong state folder",
            "stop_rule": ["budget exhausted -> stop and close out as TRUNCATED"],
            "evidence_paths": ["evidence/result.md"],
            "budget": {"agent_hours": 1, "human_minutes": 0, "compute_hours": 0},
        },
    }
    if status in ("claimed", "completed", "failed"):
        data["claimed_by"] = "agent-a"
        data["claimed_at"] = CLAIMED_AT
    data["status"] = status
    if status == "completed":
        data["closeout"] = base_closeout()
    if status == "failed":
        data["error"] = "input folder was empty"
    return data


def base_closeout(verdict: str = "CONFIRMED") -> Dict[str, Any]:
    row = {
        "field": "hypothesis",
        "observed": "10 of 10 items routed correctly",
        "delta_vs_expected": "0 misroutes observed vs 0 expected",
        "result": "PASS",
        "evidence_citation": "evidence/result.md:3",
        "verified": True,
    }
    closeout: Dict[str, Any] = {"verdict": verdict, "dod": [row]}
    if verdict == "FALSIFIED":
        row.update(result="FAIL", observed="2 of 10 misrouted", delta_vs_expected="2 misroutes vs 0 expected")
    if verdict == "TRUNCATED":
        row.update(result="UNTESTED", observed="stopped after budget exhausted", delta_vs_expected="not measured")
        closeout.update(resume=True, resume_after="agent budget refilled (source: the project budget sheet)")
    return closeout


def base_receipt() -> Dict[str, Any]:
    return {
        "date": "2026-12-02",
        "ref": "unit-b",
        "contract": "demo-001",
        "agent": "agent-a",
        "notes": "routed by the finalize script",
        "attached_artifacts": {"output": "./output.md", "evidence": "evidence/result.md"},
    }


RULES_MD = """---
states: [inbox, accepted, done]
terminal: [done]
transitions: ["inbox -> accepted", "accepted -> done"]
receipt_required_in: [done]
---
# Rules

The folder a unit sits in is its state.
"""

BRIEF_OK = """# Review brief

## What to decide in 5 minutes

1. Accept the new routing rule or keep the old one?
   - can skip: the script diff, it is covered by the validator
2. Should unrouted items wait in the inbox or move to a review folder?
   - can skip: the folder naming discussion
3. Is the budget ceiling of 1 agent hour right for the next batch?
   - can skip: the raw timing table

Skip: validator output, generated receipts, whitespace-only changes.
"""

CHECKED_NOW = "2026-12-10T00:00:00Z"


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def make_workspace(base: str) -> str:
    write(os.path.join(base, "AGENTS.md"), "# AGENTS\n")
    write(os.path.join(base, "evidence", "result.md"), "# Result\n\nAll ten items routed.\n\n## Details\n\nSee the table.\n")
    write(os.path.join(base, "contracts", "demo", "CONTRACT.md"), "# demo contract type\n")
    return base


def contract_path(base: str, name: str = "demo-001") -> str:
    return os.path.join(base, "contracts", "demo", "instances", f"{name}.yaml")


def make_topology_workspace(base: str) -> str:
    make_workspace(base)
    domain = os.path.join(base, "artifacts", "intake")
    write(os.path.join(domain, "RULES.md"), RULES_MD)
    write(os.path.join(domain, "inbox", "unit-a", "unit.md"), "---\nstatus: inbox\n---\nWaiting for the first contract.\n")
    write(os.path.join(domain, "done", "unit-b", "output.md"), "# Output\n")
    write(os.path.join(domain, "done", "unit-b", "receipt.yaml"), to_yaml(base_receipt()))
    return base


def doc(type_: str = "Fact", **fields: Any) -> str:
    meta = {"type": type_}
    meta.update(fields)
    lines = ["---"]
    for key, value in meta.items():
        if isinstance(value, (dict, list)):
            lines.append(f"{key}: {json.dumps(value)}")
        else:
            lines.append(f"{key}: {value}")
    lines += ["---", "# A fact", "", "Body text.", ""]
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------
# Runner
# ----------------------------------------------------------------------------------------------


def run_cli(argv: List[str]) -> Tuple[int, str]:
    buffer = io.StringIO()
    err = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = int(exc.code) if isinstance(exc.code, int) else 1
    return code, buffer.getvalue()


class Suite:
    def __init__(self, verbose: bool) -> None:
        self.verbose = verbose
        self.total = 0
        self.failures: List[str] = []

    def expect(self, label: str, expected: int, argv: List[str]) -> None:
        code, output = run_cli(argv)
        self.total += 1
        good = code == expected and output.rstrip().endswith("RESULT: PASS" if expected == 0 else "RESULT: FAIL")
        if good:
            if self.verbose:
                print(f"ok   [{expected}] {label}")
        else:
            tail = " | ".join(output.strip().splitlines()[-3:])
            self.failures.append(f"{label}: expected exit {expected}, got {code} ({tail})")
            print(f"FAIL [{expected}] {label}: got exit {code}: {tail}")


def _delete_path(data: Dict[str, Any], dotted: str) -> Dict[str, Any]:
    clone = copy.deepcopy(data)
    target = clone
    parts = dotted.split(".")
    for part in parts[:-1]:
        target = target[int(part)] if isinstance(target, list) else target[part]
    del target[parts[-1]]
    return clone


def _set_path(data: Dict[str, Any], dotted: str, value: Any) -> Dict[str, Any]:
    clone = copy.deepcopy(data)
    target = clone
    parts = dotted.split(".")
    for part in parts[:-1]:
        target = target[int(part)] if isinstance(target, list) else target[part]
    last = parts[-1]
    if isinstance(target, list):
        target[int(last)] = value
    else:
        target[last] = value
    return clone


def contract_cases() -> List[Tuple[str, int, Dict[str, Any]]]:
    """(label, expected exit, contract data). Shared with experiment E1."""
    ready = base_contract("ready")
    completed = base_contract("completed")
    cases: List[Tuple[str, int, Dict[str, Any]]] = [
        ("valid ready contract", 0, ready),
        ("valid draft contract", 0, _set_path(ready, "status", "draft")),
        ("valid claimed contract", 0, base_contract("claimed")),
        ("valid completed CONFIRMED", 0, completed),
        ("valid completed FALSIFIED", 0, _set_path(completed, "closeout", base_closeout("FALSIFIED"))),
        ("valid completed TRUNCATED, resume yes", 0, _set_path(completed, "closeout", base_closeout("TRUNCATED"))),
        ("valid failed after claim", 0, base_contract("failed")),
        ("valid failed cancelled before claim", 0, _set_path(_set_path(_set_path(
            ready, "status", "failed"), "error", "cancelled before claim: dependency FALSIFIED"), "closeout", None)),
        ("valid flagged contract", 0, _set_path(ready, "human_review_required", True)),
        ("valid citation to a markdown section", 0, _set_path(completed, "closeout.dod.0.evidence_citation", "evidence/result.md#Details")),
        ("valid citation line range", 0, _set_path(completed, "closeout.dod.0.evidence_citation", "evidence/result.md:1-3")),
    ]
    for key in ("id", "type", "status", "claimed_by", "claimed_at", "error", "human_review_required", "input", "output", "proposal"):
        cases.append((f"missing top-level field {key}", 1, _delete_path(ready, key)))
    for key in ("hypothesis", "expected_delta", "threshold", "falsification_condition", "stop_rule", "evidence_paths", "budget"):
        cases.append((f"missing proposal.{key}", 1, _delete_path(ready, f"proposal.{key}")))
    cases += [
        ("unknown status", 1, _set_path(ready, "status", "pending")),
        ("id not kebab-case", 1, _set_path(ready, "id", "Demo_001")),
        ("type not kebab-case", 1, _set_path(ready, "type", "Demo Type")),
        ("human_review_required not a boolean", 1, _set_path(ready, "human_review_required", "maybe")),
        ("input is null", 1, _set_path(ready, "input", None)),
        ("output is a list", 1, _set_path(ready, "output", ["x"])),
        ("empty hypothesis", 1, _set_path(ready, "proposal.hypothesis", "  ")),
        ("empty threshold", 1, _set_path(ready, "proposal.threshold", None)),
        ("empty falsification_condition", 1, _set_path(ready, "proposal.falsification_condition", "")),
        ("expected_delta is a bare number", 1, _set_path(ready, "proposal.expected_delta", 5)),
        ("expected_delta without basis", 1, _delete_path(ready, "proposal.expected_delta.basis")),
        ("expected_delta without a number", 1, _set_path(ready, "proposal.expected_delta", {"basis": "a source"})),
        ("expected_delta number is NaN", 1, _set_path(ready, "proposal.expected_delta.misroutes", math.nan)),
        ("stop_rule without arrow", 1, _set_path(ready, "proposal.stop_rule", ["if it goes badly"])),
        ("stop_rule only an arrow", 1, _set_path(ready, "proposal.stop_rule", ["->"])),
        ("stop_rule trailing arrow", 1, _set_path(ready, "proposal.stop_rule", ["budget gone ->"])),
        ("stop_rule empty list", 1, _set_path(ready, "proposal.stop_rule", [])),
        ("evidence_paths empty", 1, _set_path(ready, "proposal.evidence_paths", [])),
        ("evidence path absolute", 1, _set_path(ready, "proposal.evidence_paths", ["/etc/passwd"])),
        ("evidence path escapes the workspace", 1, _set_path(ready, "proposal.evidence_paths", ["../outside.md"])),
        ("budget empty", 1, _set_path(ready, "proposal.budget", {})),
        ("budget negative", 1, _set_path(ready, "proposal.budget.agent_hours", -5)),
        ("budget NaN", 1, _set_path(ready, "proposal.budget.agent_hours", math.nan)),
        ("budget infinite", 1, _set_path(ready, "proposal.budget.agent_hours", math.inf)),
        ("budget value is text", 1, _set_path(ready, "proposal.budget.agent_hours", "two")),
        ("budget value is a boolean", 1, _set_path(ready, "proposal.budget.agent_hours", True)),
        ("budget missing human_minutes", 1, _delete_path(ready, "proposal.budget.human_minutes")),
        ("budget missing agent_hours", 1, _delete_path(ready, "proposal.budget.agent_hours")),
        ("budget required ceiling is an empty mapping", 1, _set_path(ready, "proposal.budget.agent_hours", {})),
        ("budget required ceiling is a nested mapping", 1, _set_path(ready, "proposal.budget.agent_hours", {"a": 1})),
        ("budget extra ceiling is an empty mapping", 1, _set_path(ready, "proposal.budget.compute_hours", {})),
        ("budget with a metered pool as a nested mapping", 0, _set_path(ready, "proposal.budget.pools", {"lookups": 20, "gpu_slots": 2})),
        ("threshold is a boolean", 1, _set_path(ready, "proposal.threshold", True)),
        ("threshold is a number", 0, _set_path(ready, "proposal.threshold", 0.95)),
        ("threshold is a mapping", 0, _set_path(ready, "proposal.threshold", {"f1_min": 0.9})),
        ("priorities not a mapping", 1, _set_path(ready, "proposal.priorities", "high")),
        ("ready with claimed_by set", 1, _set_path(ready, "claimed_by", "agent-a")),
        ("ready with claimed_at set", 1, _set_path(ready, "claimed_at", CLAIMED_AT)),
        ("ready with an error", 1, _set_path(ready, "error", "boom")),
        ("ready with a close-out", 1, _set_path(ready, "closeout", base_closeout())),
        ("claimed without claimed_by", 1, _set_path(base_contract("claimed"), "claimed_by", None)),
        ("claimed without claimed_at", 1, _set_path(base_contract("claimed"), "claimed_at", None)),
        ("claimed_at is naive (no UTC offset)", 1, _set_path(base_contract("claimed"), "claimed_at", "2026-12-02T10:00:00")),
        ("claimed_at is date only", 1, _set_path(base_contract("claimed"), "claimed_at", "2026-12-02")),
        ("claimed with an error", 1, _set_path(base_contract("claimed"), "error", "boom")),
        ("claimed with a close-out", 1, _set_path(base_contract("claimed"), "closeout", base_closeout())),
        ("completed without a close-out", 1, _delete_path(completed, "closeout")),
        ("completed with an error", 1, _set_path(completed, "error", "boom")),
        ("completed without claim", 1, _set_path(completed, "claimed_by", None)),
        ("failed without error", 1, _set_path(base_contract("failed"), "error", None)),
        ("failed without claim and without cancel reason", 1, _set_path(_set_path(
            base_contract("failed"), "claimed_by", None), "claimed_at", None)),
        ("close-out: unknown verdict", 1, _set_path(completed, "closeout.verdict", "MAYBE")),
        ("close-out: dod empty", 1, _set_path(completed, "closeout.dod", [])),
        ("close-out: no hypothesis row", 1, _set_path(completed, "closeout.dod.0.field", "budget")),
        ("close-out: row not verified (merge gate)", 1, _set_path(completed, "closeout.dod.0.verified", False)),
        ("close-out: verified is text", 1, _set_path(completed, "closeout.dod.0.verified", "yes")),
        ("close-out: observed is an empty list", 1, _set_path(completed, "closeout.dod.0.observed", [])),
        ("close-out: observed is a boolean", 1, _set_path(completed, "closeout.dod.0.observed", True)),
        ("close-out: observed is a number", 0, _set_path(completed, "closeout.dod.0.observed", 10)),
        ("close-out: delta_vs_expected is an empty mapping", 1, _set_path(completed, "closeout.dod.0.delta_vs_expected", {})),
        ("close-out: unknown result", 1, _set_path(completed, "closeout.dod.0.result", "OK")),
        ("close-out: citation to a missing file", 1, _set_path(completed, "closeout.dod.0.evidence_citation", "evidence/nope.md:1")),
        ("close-out: citation line out of range", 1, _set_path(completed, "closeout.dod.0.evidence_citation", "evidence/result.md:999")),
        ("close-out: citation to a missing section", 1, _set_path(completed, "closeout.dod.0.evidence_citation", "evidence/result.md#Nope")),
        ("close-out: citation with absolute path", 1, _set_path(completed, "closeout.dod.0.evidence_citation", "/etc/hosts:1")),
        ("close-out: citation escaping the workspace", 1, _set_path(completed, "closeout.dod.0.evidence_citation", "../x.md:1")),
        ("close-out: citation not shaped as a citation", 1, _set_path(completed, "closeout.dod.0.evidence_citation", "see the report")),
        ("close-out: CONFIRMED but hypothesis FAIL", 1, _set_path(completed, "closeout.dod.0.result", "FAIL")),
        ("close-out: FALSIFIED but hypothesis PASS", 1, _set_path(completed, "closeout.verdict", "FALSIFIED")),
        ("close-out: TRUNCATED without resume", 1, _delete_path(_set_path(completed, "closeout", base_closeout("TRUNCATED")), "closeout.resume")),
        ("close-out: TRUNCATED resume yes without resume_after", 1, _delete_path(_set_path(
            completed, "closeout", base_closeout("TRUNCATED")), "closeout.resume_after")),
        ("close-out: TRUNCATED but hypothesis PASS", 1, _set_path(_set_path(
            completed, "closeout", base_closeout("TRUNCATED")), "closeout.dod.0.result", "PASS")),
        ("unfilled template placeholder", 1, _set_path(ready, "proposal.hypothesis", "replace-me: one falsifiable sentence")),
        ("unfilled placeholder, upper case", 1, _set_path(ready, "proposal.threshold", "REPLACE-ME")),
        ("contract references tmp/", 1, _set_path(ready, "input.items", "tmp/scratch/items.json")),
        ("contract references a private artifact folder", 1, _set_path(ready, "input.items", "artifacts/demo.private/notes")),
        ("contract references a p- file", 1, _set_path(ready, "input.items", "artifacts/demo/p-notes.md")),
        ("close-out: citation to a file that is not a declared evidence path", 1, _set_path(
            completed, "closeout.dod.0.evidence_citation", "contracts/demo/CONTRACT.md:1")),
        ("evidence path under tmp/", 1, _set_path(ready, "proposal.evidence_paths", ["tmp/result.md"])),
        ("evidence path in a private folder", 1, _set_path(ready, "proposal.evidence_paths", ["evidence.private/result.md"])),
        ("evidence declared as a folder, citation inside it", 0, _set_path(_set_path(
            completed, "proposal.evidence_paths", ["evidence/"]), "closeout.dod.0.evidence_citation", "evidence/result.md:3")),
        ("type does not match its folder", 1, _set_path(ready, "type", "other-type")),
    ]
    for key in ("field", "observed", "delta_vs_expected", "result", "evidence_citation", "verified"):
        cases.append((f"close-out row missing {key}", 1, _delete_path(completed, f"closeout.dod.0.{key}")))
    return cases


def run_selftest(verbose: bool = False) -> int:
    suite = Suite(verbose)
    with tempfile.TemporaryDirectory(prefix="hive-selftest-") as td:
        ws = make_workspace(os.path.join(td, "ws"))

        # --- contract (valid and invalid) ---
        for index, (label, expected, data) in enumerate(contract_cases()):
            path = contract_path(ws)
            write(path, to_yaml(data))
            suite.expect(f"contract: {label}", expected, ["contract", path])
        suite.expect("contract: missing file is a usage error", 2, ["contract", os.path.join(ws, "nope.yaml")])
        bad = contract_path(ws, "demo-001")
        write(bad, "id: demo-001\nid: demo-002\n")
        suite.expect("contract: duplicate YAML key", 1, ["contract", bad])
        write(bad, "id: demo-001\nstatus: |\n  block\n")
        suite.expect("contract: unsupported YAML (block scalar)", 1, ["contract", bad])
        write(contract_path(ws, "other-name"), to_yaml(base_contract("ready")))
        suite.expect("contract: file name differs from id", 1, ["contract", contract_path(ws, "other-name")])
        os.remove(contract_path(ws, "other-name"))

        # --- transition ---
        old_path, new_path = os.path.join(td, "old.yaml"), os.path.join(td, "new.yaml")
        ready, claimed, completed = base_contract("ready"), base_contract("claimed"), base_contract("completed")

        def transition(label: str, expected: int, old: Dict[str, Any], new: Dict[str, Any]) -> None:
            write(old_path, to_yaml(old))
            write(new_path, to_yaml(new))
            suite.expect(f"transition: {label}", expected, ["transition", old_path, new_path])

        transition("ready -> claimed", 0, ready, claimed)
        transition("claimed -> completed", 0, claimed, completed)
        transition("claimed -> failed", 0, claimed, base_contract("failed"))
        transition("draft -> ready", 0, _set_path(ready, "status", "draft"), ready)
        transition("draft edited while still draft", 0, _set_path(ready, "status", "draft"),
                   _set_path(_set_path(ready, "status", "draft"), "proposal.hypothesis", "A sharper hypothesis"))
        transition("draft -> claimed skips ready", 1, _set_path(ready, "status", "draft"), claimed)
        transition("ready -> completed skips claimed", 1, ready, completed)
        transition("completed -> ready goes backwards", 1, completed, ready)
        transition("failed -> claimed goes backwards", 1, base_contract("failed"), claimed)
        transition("proposal rewritten after ready", 1, ready, _set_path(claimed, "proposal.threshold", "anything goes"))
        transition("claimed_by changed after the claim", 1, claimed, _set_path(completed, "claimed_by", "agent-b"))
        transition("claimed_at changed after the claim", 1, claimed, _set_path(completed, "claimed_at", "2026-12-03T10:00:00Z"))
        transition("id changed", 1, ready, _set_path(claimed, "id", "demo-002"))
        transition("type changed", 1, ready, _set_path(claimed, "type", "other"))
        transition("review flag flipped after the claim", 1, _set_path(ready, "human_review_required", True),
                   _set_path(claimed, "human_review_required", False))
        transition("input changed after the contract left draft", 1, ready, _set_path(claimed, "input.items", "somewhere/else"))
        transition("output changed after the contract left draft", 1, ready, _set_path(claimed, "output.report", "somewhere/else.md"))
        transition("a completed contract may not change", 1, completed, _set_path(completed, "closeout.dod.0.observed", "something else"))
        transition("a completed contract unchanged is fine", 0, completed, completed)
        transition("a failed contract may not change", 1, base_contract("failed"), _set_path(base_contract("failed"), "error", "another reason"))

        # --- closeout (merge gate on the close-out block alone) ---
        path = contract_path(ws)
        write(path, to_yaml(completed))
        suite.expect("closeout: valid", 0, ["closeout", path])
        write(path, to_yaml(_set_path(completed, "closeout.dod.0.verified", False)))
        suite.expect("closeout: unverified row blocks the merge", 1, ["closeout", path])
        write(path, to_yaml(ready))
        suite.expect("closeout: ready contract has no close-out", 1, ["closeout", path])

        # --- receipt ---
        write(os.path.join(ws, "artifacts", "intake", "done", "unit-b", "output.md"), "# Output\n")
        receipt = os.path.join(ws, "artifacts", "intake", "done", "unit-b", "receipt.yaml")

        def receipt_case(label: str, expected: int, data: Dict[str, Any]) -> None:
            write(receipt, to_yaml(data))
            suite.expect(f"receipt: {label}", expected, ["receipt", receipt])

        good = base_receipt()
        receipt_case("valid", 0, good)
        for key in ("date", "ref", "contract", "agent", "attached_artifacts"):
            receipt_case(f"missing {key}", 1, _delete_path(good, key))
        receipt_case("carries a status field", 1, good | {"status": "done"})
        receipt_case("date is free text", 1, _set_path(good, "date", "yesterday"))
        receipt_case("ref not kebab-case", 1, _set_path(good, "ref", "Unit B"))
        receipt_case("attached artifact missing on disk", 1, _set_path(good, "attached_artifacts.output", "./nope.md"))
        receipt_case("attached workspace artifact missing", 1, _set_path(good, "attached_artifacts.evidence", "evidence/nope.md"))
        receipt_case("attached artifact in tmp/", 1, _set_path(good, "attached_artifacts.output", "tmp/out.md"))
        receipt_case("attached artifact absolute path", 1, _set_path(good, "attached_artifacts.output", "/etc/hosts"))
        receipt_case("attached artifact escapes the unit folder", 1, _set_path(good, "attached_artifacts.output", "./../x.md"))
        receipt_case("attached_artifacts empty", 1, _set_path(good, "attached_artifacts", {}))
        receipt_case("unfilled placeholder", 1, _set_path(good, "notes", "replace-me"))

        # --- topology ---
        topo = make_topology_workspace(os.path.join(td, "topo"))
        suite.expect("topology: valid domain", 0, ["topology", topo])
        domain = os.path.join(topo, "artifacts", "intake")
        write(os.path.join(domain, "archive", "x", "unit.md"), "x\n")
        suite.expect("topology: undeclared state folder", 1, ["topology", topo])
        topo = make_topology_workspace(os.path.join(td, "topo2"))
        domain = os.path.join(topo, "artifacts", "intake")
        write(os.path.join(domain, "inbox", "unit-a", "unit.md"), "---\nstatus: done\n---\n")
        suite.expect("topology: status field disagrees with the folder", 1, ["topology", topo])
        write(os.path.join(domain, "inbox", "unit-a", "unit.md"), "---\nstatus: inbox\n---\n")
        suite.expect("topology: status field agrees with the folder", 0, ["topology", topo])
        write(os.path.join(domain, "accepted", "unit-a", "unit.md"), "---\nstatus: accepted\n---\n")
        suite.expect("topology: unit present in two states", 1, ["topology", topo])
        topo = make_topology_workspace(os.path.join(td, "topo3"))
        os.remove(os.path.join(topo, "artifacts", "intake", "done", "unit-b", "receipt.yaml"))
        suite.expect("topology: terminal unit without receipt", 1, ["topology", topo])
        topo = make_topology_workspace(os.path.join(td, "topo4"))
        os.remove(os.path.join(topo, "artifacts", "intake", "RULES.md"))
        suite.expect("topology: domain without RULES.md", 1, ["topology", topo])
        topo = make_topology_workspace(os.path.join(td, "topo5"))
        write(os.path.join(topo, "artifacts", "intake", "RULES.md"), "---\nstates: [inbox, done]\nterminal: [gone]\n---\n")
        suite.expect("topology: terminal lists an undeclared state", 1, ["topology", topo])
        topo = make_topology_workspace(os.path.join(td, "topo6"))
        write(os.path.join(topo, "artifacts", "intake", "done", "unit-b", "receipt.yaml"), to_yaml(base_receipt() | {"status": "done"}))
        suite.expect("topology: receipt with a status field", 1, ["topology", topo])
        topo = make_topology_workspace(os.path.join(td, "topo7"))
        write(os.path.join(topo, "artifacts", "intake", "inbox", "stray-note.md"), "loose file\n")
        suite.expect("topology: a loose file in a state folder is refused", 1, ["topology", topo])

        # --- trust (OKF v0.3 semantics) ---
        kb = os.path.join(td, "kb")

        def trust_case(label: str, expected: int, text: str, *extra: str, now: str = CHECKED_NOW) -> None:
            write(os.path.join(kb, "fact.md"), text)
            suite.expect(f"trust: {label}", expected, ["trust", os.path.join(kb, "fact.md"), "--now", now, *extra])

        gen = '{ by: "agent/1.0", at: "2026-06-20T10:00:00Z" }'
        trust_case("no trust frontmatter is still consumable", 0, doc())
        trust_case("fresh with a future stale_after", 0, doc(stale_after='"2027-01-01T00:00:00Z"'))
        trust_case("stale when now is after stale_after", 1, doc(stale_after='"2026-09-23T00:00:00Z"'))
        trust_case("stale exactly at the instant (now >= stale_after)", 1, doc(stale_after='"2026-12-10T00:00:00Z"'))
        trust_case("fresh one second before the instant", 0, doc(stale_after='"2026-12-10T00:00:01Z"'))
        trust_case("date-only stale_after means start of that UTC day (stale)", 1, doc(stale_after='"2026-12-10"'))
        trust_case("date-only stale_after the day after is fresh", 0, doc(stale_after='"2026-12-11"'))
        trust_case("unquoted YAML-native date works too", 1, doc(stale_after="2026-09-23"))
        trust_case("malformed stale_after is never fresh", 1, doc(stale_after='"soon"'))
        trust_case("stale_after without UTC offset is malformed", 1, doc(stale_after='"2027-01-01T00:00:00"'))
        trust_case("empty stale_after equals absent", 0, doc(stale_after='""'))
        trust_case("null stale_after equals absent", 0, doc(stale_after="null"))
        trust_case("generated without by is malformed", 1, doc(generated='{ at: "2026-06-20T10:00:00Z" }'))
        trust_case("generated.at malformed", 1, doc(generated='{ by: "agent/1.0", at: "last week" }'))
        trust_case("no verification is unverified; passes without a minimum", 0, doc(generated=gen))
        trust_case("unverified fails --min-tier machine-confirmed", 1, doc(generated=gen), "--min-tier", "machine-confirmed")
        trust_case("machine verification gives machine-confirmed", 0,
                   doc(generated=gen, verified='{ by: "process:nightly", at: "2026-06-21T00:00:00Z" }'),
                   "--min-tier", "machine-confirmed")
        trust_case("machine verification fails --min-tier human-reviewed", 1,
                   doc(generated=gen, verified='{ by: "process:nightly", at: "2026-06-21T00:00:00Z" }'),
                   "--min-tier", "human-reviewed")
        trust_case("human verification gives human-reviewed", 0,
                   doc(generated=gen, verified='[{ by: "process:nightly", at: "2026-06-21T00:00:00Z" }, { by: "human:ann", at: "2026-06-22T00:00:00Z" }]'),
                   "--min-tier", "human-reviewed")
        trust_case("verification older than generated.at does not count", 1,
                   doc(generated='{ by: "agent/1.0", at: "2026-06-25T10:00:00Z" }',
                       verified='{ by: "human:ann", at: "2026-06-21T00:00:00Z" }'),
                   "--min-tier", "machine-confirmed")
        trust_case("verification at exactly generated.at counts", 0,
                   doc(generated=gen, verified='{ by: "human:ann", at: "2026-06-20T10:00:00Z" }'),
                   "--min-tier", "human-reviewed")
        trust_case("verified event without at is ignored", 1,
                   doc(generated=gen, verified='{ by: "human:ann" }'), "--min-tier", "machine-confirmed")
        trust_case("verified event without by is ignored", 1,
                   doc(generated=gen, verified='{ at: "2026-06-21T00:00:00Z" }'), "--min-tier", "machine-confirmed")
        trust_case("verified present but generated absent counts as current", 0,
                   doc(verified='{ by: "human:ann", at: "2026-06-21T00:00:00Z" }'), "--min-tier", "human-reviewed")
        trust_case("--require-generated fails a document without generated", 1, doc(), "--require-generated")
        trust_case("--require-generated passes with generated", 0, doc(generated=gen), "--require-generated")
        suite.expect("trust: --now must be a timestamp", 2, ["trust", os.path.join(kb, "fact.md"), "--now", "soon"])
        suite.expect("trust: missing path is a usage error", 2, ["trust", os.path.join(kb, "nope.md")])

        # --- brief ---
        brief = os.path.join(td, "brief.md")

        def brief_case(label: str, expected: int, text: str) -> None:
            write(brief, text)
            suite.expect(f"brief: {label}", expected, ["brief", brief])

        brief_case("valid", 0, BRIEF_OK)
        brief_case("unfilled placeholder", 1, BRIEF_OK.replace("Accept the new routing rule", "replace-me: the choice"))
        brief_case("no heading", 1, "# Review\n\nLooks good.\n")
        brief_case("heading only inside a code fence", 1, "```\n## What to decide in 5 minutes\n```\n")
        brief_case("only two decision points", 1, BRIEF_OK.replace("3. Is the budget ceiling of 1 agent hour right for the next batch?\n   - can skip: the raw timing table\n", ""))
        brief_case("six decision points", 1, BRIEF_OK.replace(
            "\nSkip:", "".join(f"{n}. Another choice {n}?\n   - can skip: detail {n}\n" for n in (4, 5, 6)) + "\nSkip:"))
        brief_case("a point without a can-skip note", 1, BRIEF_OK.replace("   - can skip: the folder naming discussion\n", ""))
        brief_case("empty can-skip note", 1, BRIEF_OK.replace("can skip: the folder naming discussion", "can skip:"))
        brief_case("no global skip-list", 1, BRIEF_OK.replace("Skip: validator output, generated receipts, whitespace-only changes.\n", ""))
        brief_case("empty global skip-list", 1, BRIEF_OK.replace("Skip: validator output, generated receipts, whitespace-only changes.", "Skip:"))
        brief_case("skip-list placed before the points does not count", 1, BRIEF_OK.replace(
            "Skip: validator output, generated receipts, whitespace-only changes.\n", "").replace(
            "## What to decide in 5 minutes\n", "## What to decide in 5 minutes\n\nSkip: everything mechanical.\n"))

        # --- claims ---
        claims_ws = make_workspace(os.path.join(td, "claims"))
        cpath = contract_path(claims_ws)
        log = os.path.join(claims_ws, "logs", "demo-001.jsonl")
        marker = os.path.join(claims_ws, "tmp", "contracts", "demo-001", ".inprocess")

        def events(*items: Tuple[str, str]) -> str:
            return "".join(json.dumps({"event": e, "agent": a, "contract": "demo-001", "timestamp": CLAIMED_AT}) + "\n" for e, a in items)

        def claims_case(label: str, expected: int, status: str, log_text: Optional[str], marker_present: bool = False) -> None:
            write(cpath, to_yaml(base_contract(status)))
            for stale in (log, marker):
                if os.path.exists(stale):
                    os.remove(stale)
            if log_text is not None:
                write(log, log_text)
            if marker_present:
                write(marker, "{}")
            suite.expect(f"claims: {label}", expected, ["claims", claims_ws])

        claims_case("clean run: start then end", 0, "completed", events(("start", "agent-a"), ("end", "agent-a")))
        claims_case("open claim with a lock", 0, "claimed", events(("start", "agent-a")), marker_present=True)
        claims_case("double claim: two starts without an end", 1, "claimed", events(("start", "agent-a"), ("start", "agent-b")), marker_present=True)
        claims_case("end without a start", 1, "completed", events(("end", "agent-a")))
        claims_case("completed but the log still shows a holder", 1, "completed", events(("start", "agent-a")))
        claims_case("claimed but the log shows no open start", 1, "claimed", events(("start", "agent-a"), ("end", "agent-a")), marker_present=True)
        claims_case("claimed_by differs from the log's holder", 1, "claimed", events(("start", "agent-b")), marker_present=True)
        claims_case("stale lock marker on a completed contract", 1, "completed", events(("start", "agent-a"), ("end", "agent-a")), marker_present=True)
        claims_case("malformed log line", 1, "completed", "not json\n")
        write(cpath, to_yaml(base_contract("completed")))
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "wb") as handle:
            handle.write(b"\xff\xfe not utf-8 \x80\n")
        suite.expect("claims: a run log that is not UTF-8 is a failure, not a crash", 1, ["claims", claims_ws])
        os.remove(log)
        write(cpath, to_yaml(base_contract("ready")))
        for stale in (log, marker):
            if os.path.exists(stale):
                os.remove(stale)
        write(contract_path(claims_ws, "demo-001-copy"), to_yaml(base_contract("ready")))
        suite.expect("claims: duplicate contract id across files", 1, ["claims", claims_ws])

        # --- all (whole workspace) ---
        full = make_topology_workspace(os.path.join(td, "full"))
        write(contract_path(full, "demo-001"), to_yaml(base_contract("completed")))
        suite.expect("all: consistent workspace", 0, ["all", full, "--now", CHECKED_NOW])
        write(contract_path(full, "demo-001"), to_yaml(_set_path(base_contract("completed"), "human_review_required", True)))
        suite.expect("all: flagged completed contract without a brief", 1, ["all", full, "--now", CHECKED_NOW])
        write(os.path.join(full, "reviews", "demo-001.md"), BRIEF_OK)
        suite.expect("all: flagged completed contract with a valid brief", 0, ["all", full, "--now", CHECKED_NOW])
        write(os.path.join(full, "reviews", "demo-001.md"), "# Review\n\nLooks fine.\n")
        suite.expect("all: flagged completed contract with an empty brief", 1, ["all", full, "--now", CHECKED_NOW])
        os.remove(os.path.join(full, "contracts", "demo", "CONTRACT.md"))
        write(os.path.join(full, "reviews", "demo-001.md"), BRIEF_OK)
        suite.expect("all: contract type without a CONTRACT.md", 1, ["all", full, "--now", CHECKED_NOW])
        write(os.path.join(full, "contracts", "demo", "CONTRACT.md"), "# demo\n")
        write(os.path.join(full, "knowledge", "old-fact.md"), doc(stale_after='"2026-01-01T00:00:00Z"'))
        suite.expect("all: stale knowledge document", 1, ["all", full, "--now", CHECKED_NOW])
        os.remove(os.path.join(full, "knowledge", "old-fact.md"))
        draft = _set_path(_delete_path(base_contract("ready"), "proposal.threshold"), "status", "draft")
        write(contract_path(full, "demo-002"), to_yaml(_set_path(draft, "id", "demo-002")))
        suite.expect("all: an incomplete draft is a note, not a failure", 0, ["all", full, "--now", CHECKED_NOW])
        os.remove(contract_path(full, "demo-002"))
        demoted = _set_path(_set_path(base_contract("completed"), "status", "draft"), "proposal.hypothesis", "")
        write(contract_path(full, "demo-001"), to_yaml(demoted))
        suite.expect("all: a completed contract demoted to draft is not excused", 1, ["all", full, "--now", CHECKED_NOW])
        write(contract_path(full, "demo-001"), to_yaml(base_contract("completed")))
        write(os.path.join(full, "contracts", "demo", "instances", "demo-009.yml"), "id: demo-009\n")
        suite.expect("all: a .yml instance file is refused, not ignored", 1, ["all", full, "--now", CHECKED_NOW])
        os.remove(os.path.join(full, "contracts", "demo", "instances", "demo-009.yml"))
        write(contract_path(full, "demo-003"), to_yaml(_set_path(_set_path(base_contract("ready"), "id", "demo-003"), "type", "other-type")))
        suite.expect("all: a contract whose type differs from its folder", 1, ["all", full, "--now", CHECKED_NOW])
        os.remove(contract_path(full, "demo-003"))
        suite.expect("all: green again after the fixes", 0, ["all", full, "--now", CHECKED_NOW])

        # --- usage ---
        suite.expect("usage: no command", 2, [])
        suite.expect("usage: unknown command", 2, ["frobnicate"])

    passed = suite.total - len(suite.failures)
    print(f"selftest: {suite.total} cases, {passed} passed, {len(suite.failures)} failed")
    print("RESULT: PASS" if not suite.failures else "RESULT: FAIL")
    return 0 if not suite.failures else 1
