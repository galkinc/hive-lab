#!/usr/bin/env python3
"""E1: does hive-check contract reject single-fault mutations of valid contracts?

Method: take valid contracts in five states; for every leaf field apply each mutation (delete, null, empty
string, wrong type, negative number); run `hive-check contract`; count rejected and accepted mutants.
Accepted mutants are listed so each can be judged: a field the validator is not meant to check (free-form),
or a gap. The valid corpus must be accepted with zero false rejections.

Run: python3 experiments/e1-validator-mutations/run.py            (prints a Markdown report)
"""

import copy
import os
import platform
import sys
import tempfile
import time
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))

from hivelib import selftest as fx  # noqa: E402

BASES = OrderedDict([
    ("ready", fx.base_contract("ready")),
    ("claimed", fx.base_contract("claimed")),
    ("completed-confirmed", fx.base_contract("completed")),
    ("completed-truncated", fx.base_contract("completed") | {"closeout": fx.base_closeout("TRUNCATED")}),
    ("failed", fx.base_contract("failed")),
])

WRONG = OrderedDict([
    ("null", None),
    ("empty-string", ""),
    ("empty-list", []),
    ("empty-mapping", {}),
    ("boolean", True),
    ("text", "__not-the-expected-type__"),
    ("negative-number", -1),
])


def leaves(value, prefix=()):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, prefix + (key,))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from leaves(item, prefix + (index,))
    else:
        yield prefix


def get(data, path):
    for part in path:
        data = data[part]
    return data


def mutate(data, path, how):
    clone = copy.deepcopy(data)
    parent = get(clone, path[:-1]) if len(path) > 1 else clone
    last = path[-1]
    if how == "delete":
        if isinstance(parent, list):
            del parent[last]
        else:
            del parent[last]
    else:
        parent[last] = copy.deepcopy(WRONG[how])
    return clone


def type_preserving(base_value, how):
    """A 'mutation' that yields another perfectly valid value of the same kind is not a fault."""
    return (isinstance(base_value, str) and how == "text") or (isinstance(base_value, bool) and how == "boolean")


def by_design(dotted, how):
    """Reason an accepted mutant is expected, or None when it needs an explanation."""
    parts = dotted.split(".")
    if parts[0] in ("input", "output"):
        return "input and output are free-form mappings of domain paths; only tmp/ and private references are checked"
    if dotted.startswith("proposal.expected_delta.") and how == "negative-number":
        return "an expected delta may be negative (a reduction)"
    if dotted == "proposal.threshold" and how == "negative-number":
        return "a threshold may be any number"
    if dotted == "proposal.budget.compute_hours" and how == "delete":
        return "only agent_hours and human_minutes are required ceilings"
    if dotted.startswith("closeout.dod.") and dotted.endswith((".observed", ".delta_vs_expected")) and how == "negative-number":
        return "an observed value or delta may be a negative number"
    return None


def main():
    started = time.time()
    rows = []  # (status, dotted path, how)
    skipped_valid = 0
    with tempfile.TemporaryDirectory(prefix="hive-e1-") as td:
        ws = fx.make_workspace(os.path.join(td, "ws"))
        path = fx.contract_path(ws)

        def accepted(data):
            fx.write(path, fx.to_yaml(data))
            code, _ = fx.run_cli(["contract", path])
            return code == 0

        valid_total = valid_ok = 0
        for label, expected, data in fx.contract_cases():
            if expected == 0:
                valid_total += 1
                valid_ok += accepted(data)
        total = rejected = equal_skipped = 0
        for status, base in BASES.items():
            for leaf in list(leaves(base)):
                base_value = get(base, leaf)
                for how in ["delete"] + list(WRONG):
                    if how != "delete" and type_preserving(base_value, how):
                        skipped_valid += 1
                        continue
                    mutant = mutate(base, leaf, how)
                    if mutant == base:
                        equal_skipped += 1
                        continue
                    total += 1
                    if accepted(mutant):
                        rows.append((status, ".".join(str(p) for p in leaf), how))
                    else:
                        rejected += 1
    explained = OrderedDict()
    unexplained = OrderedDict()
    for status, dotted, how in rows:
        reason = by_design(dotted, how)
        bucket = explained if reason else unexplained
        bucket.setdefault((dotted, reason), []).append((status, how))
    print("# E1 result: validator mutation run")
    print()
    print(f"- date: {time.strftime('%Y-%m-%d')}")
    print(f"- environment: Python {platform.python_version()} on {platform.system()} {platform.release()}")
    print("- command: `python3 experiments/e1-validator-mutations/run.py`")
    print(f"- run time: {time.time() - started:.1f} s")
    print()
    print("## Valid corpus")
    print()
    print(f"{valid_ok} of {valid_total} valid contract variants accepted (false rejections: {valid_total - valid_ok}).")
    print()
    print("## Single-fault mutants")
    print()
    print(f"- evaluated: {total} (plus {equal_skipped} identical to their base and {skipped_valid} type-preserving replacements, skipped)")
    print(f"- rejected: {rejected}")
    print(f"- accepted: {len(rows)}, of which {sum(len(v) for v in explained.values())} are explained by design "
          f"and {sum(len(v) for v in unexplained.values())} are unexplained")
    print(f"- rejection rate: {100.0 * rejected / total:.1f} % of all evaluated mutants; "
          f"{100.0 * rejected / max(1, rejected + sum(len(v) for v in unexplained.values())):.1f} % of the mutants not explained by design")
    print()
    print("## Accepted mutants explained by design")
    print()
    print("| Field | Accepted | Why that is acceptable |")
    print("| :-- | --: | :-- |")
    for (dotted, reason), items in explained.items():
        print(f"| `{dotted}` | {len(items)} | {reason} |")
    print()
    print("## Unexplained accepted mutants (each one is a validator gap)")
    print()
    if not unexplained:
        print("none")
    else:
        print("| Field | Accepted mutations (status: mutation) |")
        print("| :-- | :-- |")
        for (dotted, _), items in unexplained.items():
            print(f"| `{dotted}` | {', '.join(sorted({f'{s}: {h}' for s, h in items}))} |")
    print()
    return 0 if valid_ok == valid_total and not unexplained else 1


if __name__ == "__main__":
    sys.exit(main())