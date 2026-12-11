"""Contract checks: preregistration (proposal), status consistency, closeout (DoD) and transitions.

The checks decide COMPUTABILITY, not meaning. They can tell that a stop rule has the shape
"event -> action"; they cannot tell whether the event is observable or the hypothesis is any good.
That reading stays with a reviewer.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .core import (
    KEBAB_RE,
    PLACEHOLDER_RE,
    PRIVATE_REF_RE,
    TMP_REF_RE,
    Report,
    as_strict_instant,
    check_citation,
    citation_path,
    is_finite_number,
    is_number,
    iter_strings,
    nonempty_str,
    safe_relative_path,
)

STATUSES = ("draft", "ready", "claimed", "completed", "failed")
VERDICTS = ("CONFIRMED", "FALSIFIED", "TRUNCATED")
RESULTS = ("PASS", "FAIL", "UNTESTED", "DESCOPED")
TOP_FIELDS = (
    "id", "type", "status", "claimed_by", "claimed_at", "error",
    "human_review_required", "input", "output", "proposal",
)
PROPOSAL_FIELDS = (
    "hypothesis", "expected_delta", "threshold", "falsification_condition",
    "stop_rule", "evidence_paths", "budget",
)
BUDGET_REQUIRED = ("agent_hours", "human_minutes")
DOD_ROW_FIELDS = ("field", "observed", "delta_vs_expected", "result", "evidence_citation", "verified")
CANCELLED_PREFIX = "cancelled before claim"
ALLOWED_TRANSITIONS: Dict[str, tuple] = {
    "draft": ("draft", "ready", "failed"),
    "ready": ("ready", "claimed", "failed"),
    "claimed": ("claimed", "completed", "failed"),
    "completed": ("completed",),
    "failed": ("failed",),
}


def _walk_numbers(value: Any, out: List[Any]) -> None:
    if isinstance(value, dict):
        for item in value.values():
            _walk_numbers(item, out)
    elif isinstance(value, list):
        for item in value:
            _walk_numbers(item, out)
    elif is_number(value):
        out.append(value)


def check_proposal(prop: Any, report: Report) -> None:
    if not isinstance(prop, dict):
        report.fail("proposal: missing or not a mapping")
        return
    for key in PROPOSAL_FIELDS:
        if key not in prop:
            report.fail(f"proposal.{key}: missing")
    for key in ("hypothesis", "falsification_condition"):
        if key in prop and not nonempty_str(prop[key]):
            report.fail(f"proposal.{key}: must be a non-empty string")
    if "threshold" in prop:
        t = prop["threshold"]
        if (t is None or isinstance(t, bool) or (isinstance(t, str) and not t.strip())
                or (isinstance(t, (dict, list)) and not t)):
            report.fail("proposal.threshold: must be present and non-empty (a number, a string or a mapping; not a boolean)")
    if "expected_delta" in prop:
        ed = prop["expected_delta"]
        if not isinstance(ed, dict):
            report.fail("proposal.expected_delta: must be a mapping with a number and a 'basis' (a bare value lacks its basis)")
        else:
            numbers: List[Any] = []
            _walk_numbers({k: v for k, v in ed.items() if k != "basis"}, numbers)
            if not numbers:
                report.fail("proposal.expected_delta: must contain at least one number")
            elif not all(is_finite_number(n) for n in numbers):
                report.fail("proposal.expected_delta: numbers must be finite")
            if not nonempty_str(ed.get("basis")):
                report.fail("proposal.expected_delta: must carry a non-empty 'basis' (the prior measurement or source)")
    if "stop_rule" in prop:
        rule = prop["stop_rule"]
        entries = [rule] if isinstance(rule, str) else rule if isinstance(rule, list) else None
        if not entries or not all(nonempty_str(e) for e in entries):
            report.fail("proposal.stop_rule: must be a non-empty string or list of non-empty strings")
        else:
            for entry in entries:
                left, sep, right = entry.partition("->")
                if not sep or not left.strip() or not right.strip():
                    report.fail(f"proposal.stop_rule: {entry!r} is not shaped 'observable event -> exit action'")
    if "evidence_paths" in prop:
        ep = prop["evidence_paths"]
        if not isinstance(ep, list) or not ep or not all(nonempty_str(p) for p in ep):
            report.fail("proposal.evidence_paths: must be a non-empty list of paths")
        else:
            for p in ep:
                if not safe_relative_path(p):
                    report.fail(f"proposal.evidence_paths: {p!r} must be a workspace-relative path (no '..', no absolute path)")
                elif TMP_REF_RE.search(p) or PRIVATE_REF_RE.search(p):
                    report.fail(f"proposal.evidence_paths: {p!r} may not be under tmp/ or a private artifact")
    if "budget" in prop:
        budget = prop["budget"]
        if not isinstance(budget, dict) or not budget:
            report.fail("proposal.budget: must be a non-empty mapping of numeric ceilings")
        else:
            for key in BUDGET_REQUIRED:
                if key not in budget:
                    report.fail(f"proposal.budget: missing required ceiling '{key}'")
                elif not is_number(budget[key]):
                    report.fail(f"proposal.budget.{key}: the required ceiling must be a number, got {budget[key]!r}")
            leaves: List[Any] = []
            _walk_numbers(budget, leaves)
            flat = []

            def collect(value: Any, name: str) -> None:
                if isinstance(value, dict):
                    if not value:
                        report.fail(f"{name}: an empty mapping is not a ceiling")
                    for k, v in value.items():
                        collect(v, f"{name}.{k}")
                else:
                    flat.append((name, value))

            collect(budget, "proposal.budget")
            for name, value in flat:
                if not is_number(value):
                    report.fail(f"{name}: must be a number, got {value!r}")
                elif not is_finite_number(value) or value < 0:
                    report.fail(f"{name}: must be finite and >= 0, got {value!r}")
    if prop.get("priorities") is not None:
        pri = prop["priorities"]
        if not isinstance(pri, dict):
            report.fail("proposal.priorities: must be a mapping")
        else:
            for key in ("priority_human", "priority_auto"):
                if key in pri and not isinstance(pri[key], dict):
                    report.fail(f"proposal.priorities.{key}: must be a mapping")


def _declared(path: str, evidence_paths: List[str]) -> bool:
    """A cited path must be a declared evidence path, or inside a declared evidence folder (a path ending in /)."""
    norm = path.replace("\\", "/")
    for declared in evidence_paths:
        d = str(declared).replace("\\", "/")
        if norm == d or (d.endswith("/") and norm.startswith(d)):
            return True
    return False

def check_closeout(closeout: Any, root: str, report: Report, require_verified: bool,
                   evidence_paths: Optional[List[str]] = None) -> None:
    """DoD close-out: per-row observed/delta/result/citation/verified plus the per-contract verdict."""
    if not isinstance(closeout, dict):
        report.fail("closeout: missing or not a mapping")
        return
    verdict = closeout.get("verdict")
    if verdict not in VERDICTS:
        report.fail(f"closeout.verdict: must be one of {', '.join(VERDICTS)}, got {verdict!r}")
    dod = closeout.get("dod")
    if not isinstance(dod, list) or not dod:
        report.fail("closeout.dod: must be a non-empty list of rows")
        return
    rows: List[dict] = []
    for index, row in enumerate(dod, start=1):
        label = f"closeout.dod[{index}]"
        if not isinstance(row, dict):
            report.fail(f"{label}: must be a mapping")
            continue
        rows.append(row)
        for key in DOD_ROW_FIELDS:
            if key not in row:
                report.fail(f"{label}.{key}: missing")
        if "field" in row and not nonempty_str(row["field"]):
            report.fail(f"{label}.field: must be a non-empty string")
        for key in ("observed", "delta_vs_expected"):
            if key in row and not (nonempty_str(row[key]) or is_finite_number(row[key])):
                report.fail(f"{label}.{key}: must be a non-empty string or a finite number, got {row[key]!r}")
        if "result" in row and row["result"] not in RESULTS:
            report.fail(f"{label}.result: must be one of {', '.join(RESULTS)}, got {row['result']!r}")
        if "verified" in row and not isinstance(row["verified"], bool):
            report.fail(f"{label}.verified: must be true or false, got {row['verified']!r}")
        elif row.get("verified") is False and require_verified:
            report.fail(f"{label}: verified is false; a completed contract needs every row verified (merge gate)")
        if "evidence_citation" in row:
            problem = check_citation(root, row["evidence_citation"])
            if problem:
                report.fail(f"{label}.evidence_citation: {problem}")
            else:
                cited = citation_path(row["evidence_citation"]) or ""
                if TMP_REF_RE.search(cited) or PRIVATE_REF_RE.search(cited):
                    report.fail(f"{label}.evidence_citation: evidence may not live under tmp/ or in a private artifact ({cited})")
                elif evidence_paths is not None and not _declared(cited, evidence_paths):
                    declared_list = ", ".join(evidence_paths)
                    report.fail(f"{label}.evidence_citation: {cited} is not one of the pre-registered evidence_paths "
                                f"({declared_list})")
    hypo = [r for r in rows if r.get("field") == "hypothesis"]
    if not hypo:
        report.fail("closeout.dod: needs a row with field 'hypothesis' (the fate of the hypothesis)")
    elif verdict in VERDICTS:
        result = hypo[0].get("result")
        any_fail = any(r.get("result") == "FAIL" for r in rows)
        if verdict == "CONFIRMED" and (result != "PASS" or any_fail):
            report.fail("closeout: verdict CONFIRMED needs the hypothesis row PASS and no FAIL row")
        if verdict == "FALSIFIED" and result != "FAIL":
            report.fail("closeout: verdict FALSIFIED needs the hypothesis row FAIL")
        if verdict == "TRUNCATED" and result not in ("UNTESTED", "DESCOPED"):
            report.fail("closeout: verdict TRUNCATED means the hypothesis was not tested; its row must be UNTESTED or DESCOPED")
    if verdict == "TRUNCATED":
        if not isinstance(closeout.get("resume"), bool):
            report.fail("closeout.resume: a TRUNCATED close-out must carry resume: true or false")
        elif closeout["resume"] and not nonempty_str(closeout.get("resume_after")):
            report.fail("closeout.resume_after: resume: true needs the observable condition that lifts the blocker, with its source of record")
    elif "resume" in closeout and not isinstance(closeout["resume"], bool):
        report.fail("closeout.resume: must be true or false")


def _evidence_list(data: dict) -> Optional[List[str]]:
    prop = data.get("proposal")
    ep = prop.get("evidence_paths") if isinstance(prop, dict) else None
    return [p for p in ep if isinstance(p, str)] if isinstance(ep, list) and ep else None


def check_contract(data: Any, root: str, label: str = "contract", expected_id: Optional[str] = None,
                   expected_type: Optional[str] = None) -> Report:
    """Full check of one contract instance (already parsed)."""
    report = Report()
    if not isinstance(data, dict):
        report.fail(f"{label}: top level is not a mapping")
        return report
    for key in TOP_FIELDS:
        if key not in data:
            report.fail(f"missing top-level field: {key}")
    cid = data.get("id")
    if "id" in data and not (isinstance(cid, str) and KEBAB_RE.match(cid)):
        report.fail(f"id: must be kebab-case (lowercase letters, digits, hyphens), got {cid!r}")
    elif expected_id is not None and cid != expected_id:
        report.fail(f"id: {cid!r} does not match the file name {expected_id!r}")
    if "type" in data and not (isinstance(data["type"], str) and KEBAB_RE.match(data["type"])):
        report.fail(f"type: must be kebab-case, got {data['type']!r}")
    elif expected_type is not None and data.get("type") != expected_type:
        report.fail(f"type: {data.get('type')!r} does not match its folder contracts/{expected_type}/")
    status = data.get("status")
    if "status" in data and status not in STATUSES:
        report.fail(f"status: must be one of {', '.join(STATUSES)}, got {status!r}")
    if "human_review_required" in data and not isinstance(data["human_review_required"], bool):
        report.fail(f"human_review_required: must be true or false, got {data['human_review_required']!r}")
    for key in ("input", "output"):
        if key in data and not isinstance(data[key], dict):
            report.fail(f"{key}: must be a mapping (use {{}} when empty), got {data[key]!r}")
    for text in iter_strings(data):
        if PLACEHOLDER_RE.search(text):
            report.fail(f"unfilled template placeholder (replace-me) in {text[:60]!r}")
            break
    for text in iter_strings({"input": data.get("input"), "output": data.get("output")}):
        if TMP_REF_RE.search(text):
            report.fail(f"contracts must not reference tmp/ files: {text!r}")
        if PRIVATE_REF_RE.search(text):
            report.fail(f"contracts must not reference private artifacts (.private/ or p- files): {text!r}")

    claimed_by, claimed_at, error = data.get("claimed_by"), data.get("claimed_at"), data.get("error")
    has_claim = nonempty_str(claimed_by) and as_strict_instant(claimed_at) is not None
    if claimed_at is not None and as_strict_instant(claimed_at) is None:
        report.fail(f"claimed_at: must be an ISO 8601 timestamp with a UTC offset, got {claimed_at!r}")
    if status in ("draft", "ready"):
        if claimed_by is not None or claimed_at is not None:
            report.fail(f"status {status}: claimed_by and claimed_at must be null before a claim")
        if error is not None:
            report.fail(f"status {status}: error must be null")
        if data.get("closeout") is not None:
            report.fail(f"status {status}: a close-out cannot exist before the contract is claimed")
    elif status == "claimed":
        if not has_claim:
            report.fail("status claimed: needs claimed_by (non-empty) and claimed_at (ISO 8601 with UTC offset)")
        if error is not None:
            report.fail("status claimed: error must be null")
        if data.get("closeout") is not None:
            report.fail("status claimed: a close-out belongs to completed or failed contracts")
    elif status == "completed":
        if not has_claim:
            report.fail("status completed: needs claimed_by and claimed_at")
        if error is not None:
            report.fail("status completed: error must be null")
        check_closeout(data.get("closeout"), root, report, require_verified=True, evidence_paths=_evidence_list(data))
    elif status == "failed":
        if not nonempty_str(error):
            report.fail("status failed: needs a one-line error")
        elif not has_claim and not str(error).startswith(CANCELLED_PREFIX):
            report.fail(f"status failed: needs claimed_by and claimed_at unless the error starts with '{CANCELLED_PREFIX}'")
        if data.get("closeout") is not None:
            check_closeout(data["closeout"], root, report, require_verified=False, evidence_paths=_evidence_list(data))

    check_proposal(data.get("proposal"), report)
    if report.passed:
        report.ok(f"{label}: status {status}, proposal computable"
                  + (f", close-out verdict {data['closeout']['verdict']}" if isinstance(data.get("closeout"), dict) else ""))
    return report


def check_transition(old: Any, new: Any) -> Report:
    """Is new a legal successor of old? Checks status edges and what must stay frozen."""
    report = Report()
    if not isinstance(old, dict) or not isinstance(new, dict):
        report.fail("transition: both files must be mappings")
        return report
    old_status, new_status = old.get("status"), new.get("status")
    if old_status not in ALLOWED_TRANSITIONS or new_status not in STATUSES:
        report.fail(f"transition: unknown status in {old_status!r} -> {new_status!r}")
        return report
    if new_status not in ALLOWED_TRANSITIONS[old_status]:
        report.fail(f"transition: {old_status} -> {new_status} is not allowed "
                    f"(allowed from {old_status}: {', '.join(ALLOWED_TRANSITIONS[old_status])})")
    for key in ("id", "type"):
        if old.get(key) != new.get(key):
            report.fail(f"transition: {key} changed ({old.get(key)!r} -> {new.get(key)!r}); it is immutable")
    if old_status != "draft":
        if old.get("proposal") != new.get("proposal"):
            report.fail("transition: the proposal is frozen once the contract left draft; open a new contract instead")
        for key in ("human_review_required", "input", "output"):
            if old.get(key) != new.get(key):
                report.fail(f"transition: {key} is frozen once the contract left draft (a flag flipped after the fact would "
                            "remove the review gate); open a new contract instead")
    if old_status in ("completed", "failed") and old != new:
        report.fail(f"transition: a {old_status} contract is final; no field may change (open a new contract instead)")
    if old_status in ("claimed", "completed") and new_status in ("claimed", "completed", "failed"):
        for key in ("claimed_by", "claimed_at"):
            if old.get(key) != new.get(key):
                report.fail(f"transition: {key} changed after the claim ({old.get(key)!r} -> {new.get(key)!r}); one contract has one writer")
    if report.passed:
        report.ok(f"transition {old_status} -> {new_status} is allowed and frozen fields are unchanged")
    return report
