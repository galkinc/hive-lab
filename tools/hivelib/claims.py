"""Single-writer checks: detect double claims from contract files, run logs and lock markers.

Evidence the checks read (all written by hive-run, none by hand):
  logs/<contract-id>.jsonl                 one JSON event per line: start / end, agent, timestamp
  tmp/contracts/<contract-id>/.inprocess   lock marker created exclusively at start, removed at end
and the contract instances under contracts/<type>/instances/<id>.yaml.

Scope: this detects and prevents double claims on ONE host sharing one filesystem. It says nothing
about distributed writers; that case is untested (see experiments/).
"""

from __future__ import annotations

import glob
import json
import os
from typing import Dict, List, Tuple

from .core import Report, load_yaml_file, nonempty_str


def contract_files(root: str) -> List[str]:
    return sorted(glob.glob(os.path.join(root, "contracts", "*", "instances", "*.yaml")))


def read_events(path: str, report: Report, label: str) -> List[dict]:
    events: List[dict] = []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (UnicodeDecodeError, OSError) as exc:
        report.fail(f"{label}: cannot read the run log ({exc.__class__.__name__}); it must be UTF-8 JSON lines")
        return events
    for number, line in enumerate(lines, start=1):
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            report.fail(f"{label}:{number}: not valid JSON")
            continue
        if not isinstance(event, dict) or event.get("event") not in ("start", "end"):
            report.fail(f"{label}:{number}: event must be a JSON object with event: start|end")
            continue
        events.append(event)
    return events

def check_claims(root: str) -> Report:
    report = Report()
    files = contract_files(root)
    seen_ids: Dict[str, str] = {}
    contracts: List[Tuple[str, dict]] = []
    for path in files:
        label = os.path.relpath(path, root).replace(os.sep, "/")
        sub = Report()
        data = load_yaml_file(path, sub, label)
        if sub.errors:
            report.errors.extend(sub.errors)
            continue
        if not isinstance(data, dict) or not nonempty_str(data.get("id")):
            report.fail(f"{label}: no id; cannot check claims")
            continue
        if data["id"] in seen_ids:
            report.fail(f"{label}: duplicate contract id {data['id']!r} (also in {seen_ids[data['id']]}); one contract, one instance")
            continue
        seen_ids[data["id"]] = label
        contracts.append((label, data))

    markers_dir = os.path.join(root, "tmp", "contracts")
    checked = 0
    for label, data in contracts:
        cid, status = data["id"], data.get("status")
        marker = os.path.join(markers_dir, cid, ".inprocess")
        log_path = os.path.join(root, "logs", f"{cid}.jsonl")
        has_marker = os.path.isfile(marker)
        if has_marker and status != "claimed":
            report.fail(f"{label}: lock marker exists but status is {status!r}; a stale lock blocks the next claim")
        if status == "claimed" and not has_marker:
            report.note(f"{label}: claimed without a lock marker (claimed by hand, or on another machine); single-writer is not enforced for it")
        if not os.path.isfile(log_path):
            continue
        checked += 1
        log_label = os.path.relpath(log_path, root).replace(os.sep, "/")
        events = read_events(log_path, report, log_label)
        open_agent = None
        last_start_agent = None
        for number, event in enumerate(events, start=1):
            if event["event"] == "start":
                if open_agent is not None:
                    report.fail(f"{log_label}: double claim: a second start by {event.get('agent')!r} "
                                f"while {open_agent!r} still holds the contract (event {number})")
                open_agent = event.get("agent")
                last_start_agent = open_agent
            else:
                if open_agent is None:
                    report.fail(f"{log_label}: end without a matching start (event {number})")
                open_agent = None
        if status == "claimed" and open_agent is None and events:
            report.fail(f"{label}: status is claimed but the log shows no open start")
        if status in ("completed", "failed") and open_agent is not None:
            report.fail(f"{label}: status is {status} but the log still shows {open_agent!r} holding the contract")
        if status in ("claimed", "completed") and last_start_agent and data.get("claimed_by") != last_start_agent:
            report.fail(f"{label}: claimed_by is {data.get('claimed_by')!r} but the log's last start is by {last_start_agent!r}")
    if report.passed:
        report.ok(f"claims: {len(contracts)} contract(s) have unique ids; {checked} run log(s) show no double claim")
    return report
