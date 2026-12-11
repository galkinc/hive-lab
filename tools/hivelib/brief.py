"""Merge-gate brief check: the "What to decide in 5 minutes" section of a review document.

A human asked to approve a change gets 3-5 numbered decision points, each phrased as a choice, each
with a "can skip" note, followed by one global skip-list line. The script checks that this shape is
present and non-empty. Whether a point is really a choice (and not a summary) stays with the reviewer.
"""

from __future__ import annotations

import re
from typing import List

from .core import PLACEHOLDER_RE, Report

HEADING_RE = re.compile(r"what to decide in 5 minutes", re.IGNORECASE)
NUMBERED_RE = re.compile(r"^\s*\d+[.)]\s+\S")
CAN_SKIP_RE = re.compile(r"\bcan skip\b\s*:?\s*([A-Za-z0-9(`].*)$", re.IGNORECASE)
GLOBAL_SKIP_RE = re.compile(r"^(?:[-*]\s*)?(?:global\s+)?skip(?:[ -]?list)?\b[^:\n]*:\s*([A-Za-z0-9(`].*)$", re.IGNORECASE)
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def check_brief(text: str, label: str = "brief") -> Report:
    report = Report()
    if PLACEHOLDER_RE.search(text):
        report.fail(f"{label}: unfilled template placeholder (replace-me)")
    lines = text.splitlines()
    in_fence = False
    start = None
    for index, line in enumerate(lines):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence and line.lstrip().startswith("#") and HEADING_RE.search(line):
            start = index
            break
    if start is None:
        report.fail(f"{label}: no 'What to decide in 5 minutes' heading found outside code fences")
        return report
    end = len(lines)
    in_fence = False
    for index in range(start + 1, len(lines)):
        if FENCE_RE.match(lines[index]):
            in_fence = not in_fence
            continue
        if not in_fence and lines[index].lstrip().startswith("#"):
            end = index
            break
    visible: List[str] = []
    in_fence = False
    for line in lines[start + 1:end]:
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            visible.append(line)
    points = [i for i, line in enumerate(visible) if NUMBERED_RE.match(line) and not line[:1].isspace()]
    if not 3 <= len(points) <= 5:
        report.fail(f"{label}: {len(points)} numbered decision point(s), need 3-5")
    for n, first in enumerate(points, start=1):
        block = [visible[first]]
        for line in visible[first + 1:]:
            if line.strip() and not line[:1].isspace():
                break  # next point or a top-level line (e.g. the global skip-list) ends this point
            block.append(line)
        if not any(CAN_SKIP_RE.search(line) for line in block):
            report.fail(f"{label}: decision point {n} has no non-empty 'can skip' note")
    last = points[-1] if points else -1
    has_global = any(
        GLOBAL_SKIP_RE.match(line)
        for i, line in enumerate(visible)
        if i > last and not NUMBERED_RE.match(line) and not line[:1].isspace()
    )
    if not has_global:
        report.fail(f"{label}: no non-empty global skip-list line (a top-level 'Skip: ...' line after the last decision point)")
    if report.passed:
        report.ok(f"{label}: {len(points)} decision points, a 'can skip' note on each, a global skip-list")
    return report
