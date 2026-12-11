"""Trust tier and staleness of knowledge documents, following Open Knowledge Format (OKF) v0.3.

Source: https://github.com/open-knowledge-format/open-knowledge-format (SPEC.md, sections 5.2, 5.3, 5.5).
OKF originated at Google Cloud and is maintained as a vendor-neutral specification. This module
implements only the rules Hive relies on:

  * generated {by, at} records how the current content was made; verified [{by, at}] records who or
    what confirmed it. A bare mapping for verified is a list of one. Events lacking by or at are ignored.
  * A verification is current when verified.at >= generated.at (or generated.at is absent).
  * Tier: no current event -> unverified; current events only from non-human actors -> machine-confirmed;
    any current event from a "human:<id>" actor -> human-reviewed. Tiers are advisory, never access control.
  * stale_after is an absolute instant; the document is stale when now >= stale_after. A date-only value
    means the start of that day in UTC. Empty or null means absent. A value that cannot be parsed is
    reported as malformed and is NEVER treated as fresh.

Deliberate difference from the private validator this was distilled from: that validator rejected
date-only values; this one follows the OKF specification and accepts them.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any, Dict, List, Optional

from .core import InputError, Report, as_instant, load_frontmatter, nonempty_str

TIERS = ("unverified", "machine-confirmed", "human-reviewed")


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def analyze(meta: Dict[str, Any], now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Compute tier and staleness for one frontmatter mapping.

    Returns {tier, stale (True/False/None when stale_after is absent or malformed), problems, notes}.
    """
    now = now or _utc_now()
    problems: List[str] = []
    notes: List[str] = []

    generated_at = None
    generated = meta.get("generated")
    if generated is not None:
        if not isinstance(generated, dict) or not nonempty_str(generated.get("by")):
            problems.append("generated must be a mapping with a non-empty 'by'")
        elif generated.get("at") is not None:
            generated_at = as_instant(generated["at"])
            if generated_at is None:
                problems.append(f"generated.at is not an RFC 3339 date or date-time: {generated['at']!r}")

    events = meta.get("verified")
    if isinstance(events, dict):
        events = [events]
    elif events is None:
        events = []
    elif not isinstance(events, list):
        problems.append("verified must be a list of {by, at} events or one such mapping")
        events = []
    current: List[str] = []
    for index, event in enumerate(events, start=1):
        if not isinstance(event, dict) or not nonempty_str(event.get("by")) or event.get("at") is None:
            notes.append(f"verified[{index}] ignored (needs both by and at)")
            continue
        at = as_instant(event["at"])
        if at is None:
            notes.append(f"verified[{index}] ignored (at is not an RFC 3339 date or date-time)")
            continue
        if generated_at is None or at >= generated_at:
            current.append(event["by"])
        else:
            notes.append(f"verified[{index}] predates generated.at; shown as history, not counted")
    if not current:
        tier = "unverified"
    elif any(actor.startswith("human:") for actor in current):
        tier = "human-reviewed"
    else:
        tier = "machine-confirmed"

    stale: Optional[bool] = None
    stale_after = meta.get("stale_after")
    if stale_after is not None and not (isinstance(stale_after, str) and not stale_after.strip()):
        instant = as_instant(stale_after)
        if instant is None:
            problems.append(f"stale_after is malformed ({stale_after!r}); a malformed value is never treated as fresh")
        else:
            stale = now >= instant
    return {"tier": tier, "stale": stale, "stale_after": stale_after, "problems": problems, "notes": notes}


def _markdown_files(path: str) -> List[str]:
    if os.path.isfile(path):
        return [path]
    if not os.path.isdir(path):
        raise InputError(f"no such file or directory: {path}")
    found: List[str] = []
    for base, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.lower().endswith(".md"):
                found.append(os.path.join(base, name))
    return found


def check_trust(paths: List[str], now: Optional[dt.datetime] = None, min_tier: Optional[str] = None,
                require_generated: bool = False, display_root: Optional[str] = None) -> Report:
    report = Report()
    if min_tier is not None and min_tier not in TIERS:
        raise InputError(f"--min-tier must be one of {', '.join(TIERS)}")
    now = now or _utc_now()
    examined = 0
    for given in paths:
        explicit = os.path.isfile(given)
        for path in _markdown_files(given):
            label = os.path.relpath(path, display_root) if display_root else path
            label = label.replace(os.sep, "/")
            before = len(report.errors)
            meta, _ = load_frontmatter(path, report, label)
            if len(report.errors) > before:
                continue
            relevant = isinstance(meta, dict) and (
                nonempty_str(meta.get("type")) or any(k in meta for k in ("generated", "verified", "stale_after")))
            if not relevant:
                if explicit:
                    report.note(f"{label}: no concept frontmatter (type / generated / verified / stale_after); skipped")
                continue
            examined += 1
            result = analyze(meta, now)
            for problem in result["problems"]:
                report.fail(f"{label}: {problem}")
            for note in result["notes"]:
                report.note(f"{label}: {note}")
            if result["stale"]:
                report.fail(f"{label}: stale (stale_after {meta['stale_after']} <= now {now.strftime('%Y-%m-%dT%H:%M:%SZ')}); re-check it")
            if require_generated and "generated" not in meta:
                report.fail(f"{label}: generated is required here (machine-written artifacts record who generated them)")
            if min_tier and TIERS.index(result["tier"]) < TIERS.index(min_tier):
                report.fail(f"{label}: trust tier {result['tier']} is below the required {min_tier}")
            if any("stale_after" in p for p in result["problems"]):
                freshness = "stale_after malformed"
            else:
                freshness = "stale" if result["stale"] else ("fresh" if result["stale"] is False else "no stale_after")
            report.info(f"{label}: tier={result['tier']}, {freshness}")
    if examined == 0:
        report.note("no knowledge documents with trust or lifecycle frontmatter found")
    return report
