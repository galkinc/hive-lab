#!/usr/bin/env python3
"""E2: does a mechanical check over OKF v0.3 fields list "what should I re-check" without reasoning?

Method: generate 1000 synthetic knowledge documents (seeded) with random combinations of generated,
verified and stale_after in the forms OKF allows (quoted or YAML-native timestamps, date-only values,
bare-mapping verified, events missing by or at, empty/null/malformed stale_after). For each document an
oracle written separately from hivelib computes the expected trust tier and staleness from the rules of
SPEC.md v0.3 (sections 5.2, 5.3, 5.5). `hive-check trust` must agree on every document.

Limits (also stated in the log): the oracle and the implementation share an author, so agreement shows
internal consistency, not correctness against the specification. The boundary table at the end lists the
cases so a reader can check them against SPEC.md.

Run: python3 experiments/e2-okf-seam/run.py
"""

import datetime as dt
import os
import platform
import random
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))

from hivelib import selftest as fx  # noqa: E402

NOW = dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)
NOW_TEXT = "2026-12-10T00:00:00Z"
START = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
ACTORS = ["human:ann", "process:nightly", "agent/2.0", "team:finance", "human:ben"]


# ---------------------------------------------------------------- the oracle (no hivelib imports)
def oracle_instant(kind, value):
    """Instant for a generated timestamp description, or None when malformed. kind: dt|date|bad|naive."""
    if kind == "dt":
        return value
    if kind == "date":
        return dt.datetime(value.year, value.month, value.day, tzinfo=dt.timezone.utc)
    return None


def oracle(doc):
    problems = []
    gen_at = None
    if doc["generated"] is not None:
        if doc["generated"]["by"] is None:
            problems.append("generated.by")
        elif doc["generated"]["at"] is not None:
            gen_at = oracle_instant(*doc["generated"]["at"])
            if gen_at is None:
                problems.append("generated.at")
    current = []
    for event in doc["verified"]:
        if event["by"] is None or event["at"] is None:
            continue
        at = oracle_instant(*event["at"])
        if at is None:
            continue
        if gen_at is None or at >= gen_at:
            current.append(event["by"])
    if not current:
        tier = "unverified"
    elif any(a.startswith("human:") for a in current):
        tier = "human-reviewed"
    else:
        tier = "machine-confirmed"
    stale = None
    sa = doc["stale_after"]
    if sa is not None:
        instant = oracle_instant(*sa)
        if instant is None:
            problems.append("stale_after")
        else:
            stale = NOW >= instant
    return tier, stale, problems


# ---------------------------------------------------------------- document generator
def render_ts(kind, value, quoted):
    if kind == "dt":
        text = value.strftime("%Y-%m-%dT%H:%M:%SZ")
    elif kind == "date":
        text = value.strftime("%Y-%m-%d")
    elif kind == "naive":
        text = value.strftime("%Y-%m-%dT%H:%M:%S")
    else:
        text = "next-tuesday"
    return f'"{text}"' if quoted or kind in ("bad", "naive") else text


def random_ts(rng, lo, hi, allow_bad=True):
    pick = rng.random()
    span = int((hi - lo).total_seconds())
    when = lo + dt.timedelta(seconds=rng.randrange(span))
    if pick < 0.55:
        return ("dt", when)
    if pick < 0.85:
        return ("date", when.date())
    if allow_bad and pick < 0.93:
        return ("bad", when)
    if allow_bad:
        return ("naive", when)
    return ("dt", when)


def generate(rng):
    doc = {"generated": None, "verified": [], "stale_after": None, "stale_raw": "absent", "bare": False}
    if rng.random() < 0.75:
        at = None
        if rng.random() < 0.9:
            at = random_ts(rng, START, NOW - dt.timedelta(days=1), allow_bad=rng.random() < 0.1)
        doc["generated"] = {"by": rng.choice(ACTORS[1:3]) if rng.random() > 0.05 else None, "at": at}
    count = rng.choice([0, 0, 1, 1, 2, 3])
    for _ in range(count):
        base = oracle_instant(*doc["generated"]["at"]) if doc["generated"] and doc["generated"]["at"] else None
        lo = (base - dt.timedelta(days=20)) if base else START
        hi = (base + dt.timedelta(days=20)) if base else NOW
        if hi <= lo:
            hi = lo + dt.timedelta(days=1)
        if base and rng.random() < 0.25:
            ts = ("dt", base)  # exactly at generated.at
        else:
            ts = random_ts(rng, lo, hi, allow_bad=rng.random() < 0.1)
        by = rng.choice(ACTORS)
        event = {"by": by if rng.random() > 0.08 else None, "at": ts if rng.random() > 0.08 else None}
        doc["verified"].append(event)
    doc["bare"] = len(doc["verified"]) == 1 and rng.random() < 0.4
    pick = rng.random()
    if pick < 0.3:
        doc["stale_raw"] = "absent"
    elif pick < 0.35:
        doc["stale_raw"] = "empty"
    elif pick < 0.4:
        doc["stale_raw"] = "null"
    else:
        doc["stale_after"] = random_ts(rng, NOW - dt.timedelta(days=60), NOW + dt.timedelta(days=60),
                                       allow_bad=rng.random() < 0.15)
        doc["stale_raw"] = "set"
    return doc


def render(doc, rng):
    lines = ["---", "type: Fact"]
    if doc["generated"] is not None:
        g = doc["generated"]
        parts = []
        if g["by"] is not None:
            parts.append(f'by: "{g["by"]}"')
        if g["at"] is not None:
            parts.append("at: " + render_ts(*g["at"], rng.random() < 0.5))
        lines.append("generated: { " + ", ".join(parts) + " }")
    if doc["verified"]:
        def event_text(e):
            parts = []
            if e["by"] is not None:
                parts.append(f'by: "{e["by"]}"')
            if e["at"] is not None:
                parts.append("at: " + render_ts(*e["at"], rng.random() < 0.5))
            return "{ " + ", ".join(parts) + " }"
        if doc["bare"]:
            lines.append("verified: " + event_text(doc["verified"][0]))
        else:
            lines.append("verified:")
            for e in doc["verified"]:
                lines.append("  - " + event_text(e))
    if doc["stale_raw"] == "empty":
        lines.append('stale_after: ""')
    elif doc["stale_raw"] == "null":
        lines.append("stale_after: null")
    elif doc["stale_after"] is not None:
        lines.append("stale_after: " + render_ts(*doc["stale_after"], rng.random() < 0.5))
    lines += ["---", "# A synthetic fact", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- boundary table
BOUNDARY = [
    ("now equals stale_after (stale when now >= stale_after)", 'stale_after: "2026-12-10T00:00:00Z"', None, True, "5.5"),
    ("one second before stale_after is fresh", 'stale_after: "2026-12-10T00:00:01Z"', None, False, "5.5"),
    ("date-only quoted: start of that UTC day (stale at 00:00:00Z)", 'stale_after: "2026-12-10"', None, True, "5, 5.5"),
    ("date-only YAML-native: the same", "stale_after: 2026-12-10", None, True, "5"),
    ("date-only the next day is fresh", 'stale_after: "2026-12-11"', None, False, "5"),
    ("malformed stale_after is never fresh", 'stale_after: "soon"', "malformed", None, "5.5"),
    ("empty stale_after equals absent", 'stale_after: ""', None, None, "5.5"),
    ("verification at exactly generated.at is current", 'generated: { by: "agent/1.0", at: "2026-06-01T00:00:00Z" }\nverified: { by: "human:ann", at: "2026-06-01T00:00:00Z" }', None, None, "5.3"),
    ("verification before generated.at is not current", 'generated: { by: "agent/1.0", at: "2026-06-02T00:00:00Z" }\nverified: { by: "human:ann", at: "2026-06-01T00:00:00Z" }', None, None, "5.3"),
    ("only non-human verifier gives machine-confirmed", 'verified: { by: "process:nightly", at: "2026-06-01T00:00:00Z" }', None, None, "5.3"),
]


def main():
    started = time.time()
    rng = random.Random(2026)
    docs = [generate(rng) for _ in range(1000)]
    mismatches = []
    counts = {"unverified": 0, "machine-confirmed": 0, "human-reviewed": 0}
    stale_expected = malformed_expected = 0
    with tempfile.TemporaryDirectory(prefix="hive-e2-") as td:
        kb = os.path.join(td, "kb")
        for index, doc in enumerate(docs):
            fx.write(os.path.join(kb, f"fact-{index:04d}.md"), render(doc, rng))
        scan_started = time.time()
        code, out = fx.run_cli(["trust", kb, "--now", NOW_TEXT])
        scan_seconds = time.time() - scan_started
        tiers, flags, failures = {}, {}, {}
        for line in out.splitlines():
            m = re.match(r"INFO: (?:.*[\\/])?(fact-\d+\.md): tier=([a-z-]+), (fresh|stale|no stale_after|stale_after malformed)", line)
            if m:
                tiers[m.group(1)] = m.group(2)
                flags[m.group(1)] = m.group(3)
            m = re.match(r"FAIL: (?:.*[\\/])?(fact-\d+\.md): (.*)", line)
            if m:
                failures.setdefault(m.group(1), []).append(m.group(2))
        for index, doc in enumerate(docs):
            name = f"fact-{index:04d}.md"
            tier, stale, problems = oracle(doc)
            counts[tier] += 1
            stale_expected += 1 if stale else 0
            malformed_expected += 1 if problems else 0
            got_fail = failures.get(name, [])
            got_stale = any("stale (stale_after" in f for f in got_fail) or flags.get(name) == "stale"
            got_problem = any("malformed" in f or "generated" in f for f in got_fail)
            if tiers.get(name) != tier:
                mismatches.append((name, "tier", tier, tiers.get(name)))
            if bool(problems) != got_problem:
                mismatches.append((name, "problems", problems, got_fail))
            elif not problems and bool(stale) != got_stale:
                mismatches.append((name, "stale", stale, got_fail or flags.get(name)))

        # boundary table
        boundary_rows = []
        for label, frontmatter, expect_problem, expect_stale, section in BOUNDARY:
            path = os.path.join(td, "boundary.md")
            fx.write(path, "---\ntype: Fact\n" + frontmatter + "\n---\nbody\n")
            code_b, out_b = fx.run_cli(["trust", path, "--now", NOW_TEXT])
            if expect_problem == "malformed":
                good = code_b == 1 and "malformed" in out_b
            elif expect_stale is True:
                good = code_b == 1 and "stale (stale_after" in out_b
            elif expect_stale is False:
                good = code_b == 0 and "fresh" in out_b
            else:
                good = code_b == 0
            tier_seen = re.search(r"tier=([a-z-]+)", out_b)
            boundary_rows.append((label, section, tier_seen.group(1) if tier_seen else "-", "ok" if good else "MISMATCH"))

    print("# E2 result: OKF v0.3 trust and staleness check")
    print()
    print(f"- date: {time.strftime('%Y-%m-%d')}")
    print(f"- environment: Python {platform.python_version()} on {platform.system()} {platform.release()}")
    print("- command: `python3 experiments/e2-okf-seam/run.py`")
    print(f"- evaluation instant: {NOW_TEXT}; documents: {len(docs)}; seed: 2026")
    print(f"- run time: {time.time() - started:.1f} s (scanning the 1000 documents with hive-check trust: {scan_seconds:.2f} s)")
    print()
    print("## Agreement with the oracle")
    print()
    print(f"- documents with a malformed field (reported, never treated as fresh): {malformed_expected}")
    print(f"- documents the oracle expects to be stale: {stale_expected}")
    print(f"- tier distribution (oracle): {counts}")
    print(f"- disagreements between hive-check and the oracle: {len(mismatches)}")
    for item in mismatches[:10]:
        print(f"  - {item}")
    print()
    print("## Boundary cases (check them against SPEC.md)")
    print()
    print("| Case | SPEC section | tier | result |")
    print("| :-- | :-- | :-- | :-- |")
    for label, section, tier, verdict in boundary_rows:
        print(f"| {label} | {section} | {tier} | {verdict} |")
    print()
    bad = len(mismatches) + sum(1 for r in boundary_rows if r[3] != "ok")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
