"""Shared helpers for hive-check: reports, file loading, instants and citation resolution."""

from __future__ import annotations

import datetime as dt
import math
import os
import re
from typing import Any, List, Optional, Tuple

from . import miniyaml

KEBAB_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TMP_REF_RE = re.compile(r"(^|[\\/])tmp[\\/]")
PLACEHOLDER_RE = re.compile(r"replace-me", re.IGNORECASE)
PRIVATE_REF_RE = re.compile(r"\.private([\\/]|$)|(^|[\\/])p-[^\\/]+$")


class InputError(Exception):
    """Usage or input problem (missing file, unreadable path). Maps to exit code 2."""


class Report:
    """Collects check results. FAIL lines make the report fail; OK and NOTE lines are informational."""

    def __init__(self) -> None:
        self.errors: List[str] = []
        self.oks: List[str] = []
        self.notes: List[str] = []
        self.infos: List[str] = []

    def fail(self, message: str) -> None:
        self.errors.append(message)

    def ok(self, message: str) -> None:
        self.oks.append(message)

    def note(self, message: str) -> None:
        self.notes.append(message)

    def info(self, message: str) -> None:
        """A per-item line that is not a verdict (for example a document's trust tier)."""
        self.infos.append(message)

    @property
    def passed(self) -> bool:
        return not self.errors

    def extend(self, other: "Report", prefix: str = "") -> None:
        self.errors.extend(prefix + e for e in other.errors)
        self.oks.extend(prefix + o for o in other.oks)
        self.notes.extend(prefix + n for n in other.notes)
        self.infos.extend(prefix + i for i in other.infos)

    def emit(self, out=print) -> int:
        for n in self.notes:
            out(f"NOTE: {n}")
        for e in self.errors:
            out(f"FAIL: {e}")
        for o in self.oks:
            out(f"OK: {o}")
        for i in self.infos:
            out(f"INFO: {i}")
        out("RESULT: PASS" if self.passed else "RESULT: FAIL")
        return 0 if self.passed else 1


def read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        raise InputError(f"no such file: {path}")
    except IsADirectoryError:
        raise InputError(f"expected a file, got a directory: {path}")
    except UnicodeDecodeError:
        raise InputError(f"not valid UTF-8: {path}")
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}")


def load_yaml_file(path: str, report: Report, label: Optional[str] = None) -> Any:
    """Parse a YAML-subset file; on a syntax error add a FAIL line and return None."""
    label = label or path
    text = read_text(path)
    try:
        return miniyaml.loads(text)
    except miniyaml.YamlError as exc:
        report.fail(f"{label}: {exc}")
        return None


def load_frontmatter(path: str, report: Report, label: Optional[str] = None) -> Tuple[Optional[dict], str]:
    label = label or path
    text = read_text(path)
    try:
        meta, body, _ = miniyaml.split_frontmatter(text)
    except miniyaml.YamlError as exc:
        report.fail(f"{label}: frontmatter: {exc}")
        return None, ""
    return meta, body


def find_root(start: str) -> str:
    """Workspace root: nearest parent holding AGENTS.md or a .hive directory; else the start directory."""
    current = os.path.abspath(start if os.path.isdir(start) else os.path.dirname(start))
    probe = current
    while True:
        if os.path.isfile(os.path.join(probe, "AGENTS.md")) or os.path.isdir(os.path.join(probe, ".hive")):
            return probe
        parent = os.path.dirname(probe)
        if parent == probe:
            return current
        probe = parent


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_finite_number(value: Any) -> bool:
    return is_number(value) and math.isfinite(value)


def nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def as_instant(value: Any) -> Optional[dt.datetime]:
    """A timezone-aware instant from a YAML timestamp or an ISO string; None if not one.

    Date-only values mean the start of that day in UTC (the OKF v0.3 rule). Naive date-times are rejected.
    """
    if isinstance(value, dt.datetime):
        return value if value.tzinfo is not None else None
    if isinstance(value, dt.date):
        return dt.datetime(value.year, value.month, value.day, tzinfo=dt.timezone.utc)
    if isinstance(value, str):
        parsed = miniyaml.parse_timestamp(value.strip())
        if parsed is None:
            return None
        return as_instant(parsed)
    return None


def as_strict_instant(value: Any) -> Optional[dt.datetime]:
    """Like as_instant but date-only values are refused: a claim time needs a time of day and an offset."""
    if isinstance(value, str):
        parsed = miniyaml.parse_timestamp(value.strip())
        return parsed if isinstance(parsed, dt.datetime) and parsed.tzinfo is not None else None
    if isinstance(value, dt.datetime):
        return value if value.tzinfo is not None else None
    return None


def safe_relative_path(path: str) -> bool:
    """True for a repo-relative path with no drive, no leading slash and no '..' segment."""
    if not path or path.startswith(("/", "\\")) or "://" in path:
        return False
    if re.match(r"^[A-Za-z]:", path):
        return False
    parts = re.split(r"[\\/]+", path)
    return ".." not in parts


def iter_strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from iter_strings(item)


_LINES_RE = re.compile(r"^(?P<path>.+?):(?P<a>\d+)(?:-(?P<b>\d+))?$")
_SECTION_RE = re.compile(r"^(?P<path>[^#]+)#(?P<section>\S.*)$")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"\s+", "-", cleaned.strip())


def markdown_headings(lines: List[str]) -> List[str]:
    headings: List[str] = []
    in_fence = False
    for line in lines:
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(line)
        if m:
            headings.append(m.group(1))
    return headings


def citation_path(citation: str) -> Optional[str]:
    """The path part of a `path:N`, `path:A-B` or `path#section` citation, or None if it is not shaped like one."""
    if not isinstance(citation, str):
        return None
    text = citation.strip()
    m = _LINES_RE.match(text) or _SECTION_RE.match(text)
    return m.group("path") if m else None


def check_citation(root: str, citation: str) -> Optional[str]:
    """None when `path:N`, `path:A-B` or `path#section` resolves inside root; else an error message."""
    if not isinstance(citation, str) or not citation.strip():
        return "citation is empty"
    citation = citation.strip()
    kind = None
    m = _LINES_RE.match(citation)
    if m:
        kind = "lines"
    else:
        m = _SECTION_RE.match(citation)
        if m:
            kind = "section"
    if kind is None:
        return f"{citation!r} is not shaped path:N, path:A-B or path#section"
    rel = m.group("path")
    if not safe_relative_path(rel):
        return f"{citation!r}: absolute or repo-escaping paths are not valid citations"
    full = os.path.realpath(os.path.join(root, rel))
    root_real = os.path.realpath(root)
    if full != root_real and not full.startswith(root_real + os.sep):
        return f"{citation!r}: path escapes the workspace"
    if not os.path.isfile(full):
        return f"{citation!r}: file does not exist"
    try:
        with open(full, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError as exc:
        return f"{citation!r}: cannot read file ({exc})"
    if kind == "lines":
        a = int(m.group("a"))
        b = int(m.group("b")) if m.group("b") else a
        if a < 1 or b < a or b > len(lines):
            return f"{citation!r}: lines out of range ({rel} has {len(lines)} lines)"
        return None
    section = m.group("section").strip()
    if not rel.lower().endswith((".md", ".markdown")):
        return f"{citation!r}: sections resolve in Markdown files only"
    want, want_slug = section.lower(), _slug(section)
    for heading in markdown_headings(lines):
        if heading.lower() == want or (want_slug and _slug(heading) == want_slug):
            return None
    return f"{citation!r}: no heading {section!r} in {rel}"
