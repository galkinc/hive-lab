"""Receipt and topology checks.

A receipt records what happened to one unit of work. It never carries a status: the folder the unit
sits in is the state. Topology checks guard the two ways state can lie: a status field that disagrees
with the folder, and a unit that exists in two state folders at once.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import List

from . import miniyaml
from .core import (
    KEBAB_RE,
    PLACEHOLDER_RE,
    PRIVATE_REF_RE,
    TMP_REF_RE,
    InputError,
    Report,
    load_frontmatter,
    iter_strings,
    load_yaml_file,
    nonempty_str,
    safe_relative_path,
)

RECEIPT_REQUIRED = ("date", "ref", "contract", "agent", "attached_artifacts")


def _is_iso_date(value) -> bool:
    if isinstance(value, (dt.date, dt.datetime)):
        return True
    return isinstance(value, str) and miniyaml.parse_timestamp(value.strip()) is not None


def check_receipt_data(data, receipt_dir: str, root: str, label: str) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.fail(f"{label}: top level is not a mapping")
        return report
    for text in iter_strings(data):
        if PLACEHOLDER_RE.search(text):
            report.fail(f"{label}: unfilled template placeholder (replace-me) in {text[:60]!r}")
            break
    for key in RECEIPT_REQUIRED:
        if key not in data:
            report.fail(f"{label}: missing field {key}")
    if "status" in data:
        report.fail(f"{label}: receipts carry no status field (state = folder location)")
    if "date" in data and not _is_iso_date(data["date"]):
        report.fail(f"{label}: date must be an ISO 8601 date or date-time, got {data['date']!r}")
    for key in ("ref", "contract"):
        if key in data and not (isinstance(data[key], str) and KEBAB_RE.match(data[key])):
            report.fail(f"{label}: {key} must be kebab-case, got {data[key]!r}")
    if "agent" in data and not nonempty_str(data["agent"]):
        report.fail(f"{label}: agent must be a non-empty string")
    if "notes" in data and not isinstance(data["notes"], str):
        report.fail(f"{label}: notes must be a string")
    attached = data.get("attached_artifacts")
    if "attached_artifacts" in data:
        if not isinstance(attached, dict) or not attached:
            report.fail(f"{label}: attached_artifacts must be a non-empty mapping")
        else:
            for name, path in attached.items():
                if not nonempty_str(path):
                    report.fail(f"{label}: attached_artifacts.{name} must be a path string")
                    continue
                if TMP_REF_RE.search(path):
                    report.fail(f"{label}: attached_artifacts.{name}: receipts must not reference tmp/ ({path})")
                    continue
                if PRIVATE_REF_RE.search(path) and not path.startswith("./"):
                    # private artifacts are allowed only inside the unit folder (receipts are local)
                    report.fail(f"{label}: attached_artifacts.{name}: private artifact outside the unit folder ({path})")
                    continue
                if path.startswith("./"):
                    rel = path[2:]
                    if not safe_relative_path(rel):
                        report.fail(f"{label}: attached_artifacts.{name}: {path!r} escapes the unit folder")
                    elif not os.path.exists(os.path.join(receipt_dir, rel)):
                        report.fail(f"{label}: attached_artifacts.{name}: {path} does not exist")
                else:
                    if not safe_relative_path(path):
                        report.fail(f"{label}: attached_artifacts.{name}: {path!r} must be relative to the workspace root")
                    elif not os.path.exists(os.path.join(root, path)):
                        report.fail(f"{label}: attached_artifacts.{name}: {path} does not exist")
    if report.passed:
        report.ok(f"{label}: receipt complete, {len(attached)} attached artifact(s) exist")
    return report


def check_receipt(path: str, root: str) -> Report:
    report = Report()
    data = load_yaml_file(path, report)
    if report.errors:
        return report
    return check_receipt_data(data, os.path.dirname(os.path.abspath(path)), root, path)


def _string_list(value, name: str, report: Report, label: str) -> List[str]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and KEBAB_RE.match(v) for v in value):
        report.fail(f"{label}: {name} must be a non-empty list of kebab-case state names")
        return []
    return list(value)


def check_topology(root: str) -> Report:
    """Check every artifacts/<domain>/ against the states declared in its RULES.md frontmatter."""
    report = Report()
    artifacts = os.path.join(root, "artifacts")
    if not os.path.isdir(artifacts):
        report.note("no artifacts/ directory; topology check skipped")
        return report
    domains = sorted(d for d in os.listdir(artifacts)
                     if os.path.isdir(os.path.join(artifacts, d)) and not d.startswith("."))
    checked_units = 0
    for domain in domains:
        domain_dir = os.path.join(artifacts, domain)
        rules_path = os.path.join(domain_dir, "RULES.md")
        label = f"artifacts/{domain}"
        if not os.path.isfile(rules_path):
            report.fail(f"{label}: missing RULES.md (every domain declares its states and transitions)")
            continue
        meta, _ = load_frontmatter(rules_path, report, f"{label}/RULES.md")
        if meta is None:
            if not any(e.startswith(f"{label}/RULES.md") for e in report.errors):
                report.fail(f"{label}/RULES.md: needs a frontmatter block declaring states")
            continue
        states = _string_list(meta.get("states"), "states", report, f"{label}/RULES.md")
        terminal = _string_list(meta.get("terminal"), "terminal", report, f"{label}/RULES.md") if "terminal" in meta else []
        needs_receipt = (_string_list(meta.get("receipt_required_in"), "receipt_required_in", report, f"{label}/RULES.md")
                         if "receipt_required_in" in meta else [])
        if not states:
            continue
        for name, group in (("terminal", terminal), ("receipt_required_in", needs_receipt)):
            for state in group:
                if state not in states:
                    report.fail(f"{label}/RULES.md: {name} lists {state!r}, which is not a declared state")
        transitions = meta.get("transitions", [])
        if not isinstance(transitions, list):
            report.fail(f"{label}/RULES.md: transitions must be a list of 'from -> to' strings")
            transitions = []
        for edge in transitions:
            left, sep, right = str(edge).partition("->")
            if not sep or left.strip() not in states or right.strip() not in states:
                report.fail(f"{label}/RULES.md: transition {edge!r} must be 'state -> state' using declared states")
        present = sorted(d for d in os.listdir(domain_dir)
                         if os.path.isdir(os.path.join(domain_dir, d)) and not d.startswith("."))
        for folder in present:
            if folder not in states:
                report.fail(f"{label}/{folder}: folder is not a declared state ({', '.join(states)})")
        seen = {}
        for state in states:
            state_dir = os.path.join(domain_dir, state)
            if not os.path.isdir(state_dir):
                continue
            for entry in sorted(os.listdir(state_dir)):
                if os.path.isfile(os.path.join(state_dir, entry)) and entry != ".gitkeep":
                    report.fail(f"{label}/{state}/{entry}: a loose file in a state folder; units are folders, so this file is never checked")
            for unit in sorted(d for d in os.listdir(state_dir)
                               if os.path.isdir(os.path.join(state_dir, d)) and not d.startswith(".")):
                checked_units += 1
                unit_dir = os.path.join(state_dir, unit)
                unit_label = f"{label}/{state}/{unit}"
                if not KEBAB_RE.match(unit):
                    report.fail(f"{unit_label}: unit folder names must be kebab-case")
                if unit in seen:
                    report.fail(f"{unit_label}: unit also exists in state {seen[unit]!r}; a unit lives in exactly one state folder")
                seen[unit] = state
                unit_md = os.path.join(unit_dir, "unit.md")
                if os.path.isfile(unit_md):
                    unit_meta, _ = load_frontmatter(unit_md, report, f"{unit_label}/unit.md")
                    if unit_meta and "status" in unit_meta and unit_meta["status"] != state:
                        report.fail(f"{unit_label}/unit.md: status field {unit_meta['status']!r} disagrees with the folder {state!r}")
                if state in needs_receipt:
                    receipt = os.path.join(unit_dir, "receipt.yaml")
                    if not os.path.isfile(receipt):
                        report.fail(f"{unit_label}: state {state!r} requires a receipt.yaml")
                    else:
                        sub = check_receipt(receipt, root)
                        report.extend(_failures_only(sub))
    if report.passed and checked_units:
        report.ok(f"topology: {checked_units} unit(s) in {len(domains)} domain(s) match their declared states")
    return report


def _failures_only(sub: Report) -> Report:
    """Keep only failures and notes of a sub-report (its OK line is replaced by the caller's summary)."""
    trimmed = Report()
    trimmed.errors = list(sub.errors)
    trimmed.notes = list(sub.notes)
    return trimmed


__all__ = ["check_receipt", "check_receipt_data", "check_topology", "InputError"]
