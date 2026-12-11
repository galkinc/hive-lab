"""Whole-workspace check used by `hive-check all <workspace>`."""

from __future__ import annotations

import datetime as dt
import glob
import os
from typing import Optional

from .artifacts import check_topology
from .brief import check_brief
from .claims import check_claims, contract_files
from .contract import check_contract
from .core import Report, load_yaml_file, read_text
from .trust import check_trust


def check_workspace(root: str, now: Optional[dt.datetime] = None) -> Report:
    report = Report()
    if not os.path.isdir(root):
        report.fail(f"not a directory: {root}")
        return report

    files = contract_files(root)
    type_dirs = set()
    counts = {"contracts": 0, "drafts": 0}
    for path in files:
        label = os.path.relpath(path, root).replace(os.sep, "/")
        stem = os.path.splitext(os.path.basename(path))[0]
        type_dirs.add(os.path.dirname(os.path.dirname(path)))
        loaded = Report()
        data = load_yaml_file(path, loaded, label)
        if loaded.errors:
            report.errors.extend(loaded.errors)
            continue
        result = check_contract(data, root, label, expected_id=stem,
                                expected_type=os.path.basename(os.path.dirname(os.path.dirname(path))))
        pristine_draft = (isinstance(data, dict) and data.get("status") == "draft"
                          and all(data.get(key) is None for key in ("claimed_by", "claimed_at", "error", "closeout")))
        if pristine_draft and not result.passed:
            counts["drafts"] += 1
            for message in result.errors:
                report.note(f"{label}: draft is not ready yet: {message}")
            continue
        counts["contracts"] += 1
        report.extend(result)
        if (isinstance(data, dict) and data.get("status") == "completed"
                and data.get("human_review_required") is True):
            brief_path = os.path.join(root, "reviews", f"{data.get('id')}.md")
            brief_label = f"reviews/{data.get('id')}.md"
            if not os.path.isfile(brief_path):
                report.fail(f"{label}: flagged contract (human_review_required: true) is completed but {brief_label} does not exist")
            else:
                report.extend(check_brief(read_text(brief_path), brief_label))
    for stray in sorted(glob.glob(os.path.join(root, "contracts", "*", "instances", "*"))):
        name = os.path.basename(stray)
        if os.path.isfile(stray) and not name.endswith(".yaml") and name != ".gitkeep":
            report.fail(f"{os.path.relpath(stray, root).replace(os.sep, '/')}: contract instances must be .yaml files; "
                        "this file is never checked")
    for type_dir in sorted(type_dirs):
        if not os.path.isfile(os.path.join(type_dir, "CONTRACT.md")):
            report.fail(f"contracts/{os.path.basename(type_dir)}: has instances but no CONTRACT.md (the type specification)")
    if not files:
        report.note("no contract instances found under contracts/*/instances/")

    report.extend(check_topology(root))
    report.extend(check_claims(root))
    knowledge = os.path.join(root, "knowledge")
    if os.path.isdir(knowledge):
        report.extend(check_trust([knowledge], now=now, display_root=root))
    if report.passed:
        report.ok(f"workspace {os.path.basename(os.path.abspath(root))}: {counts['contracts']} contract(s) checked"
                  + (f", {counts['drafts']} draft(s) not yet ready" if counts["drafts"] else ""))
    return report
