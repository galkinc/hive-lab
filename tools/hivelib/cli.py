"""Command-line interface of hive-check.

Exit codes: 0 PASS, 1 FAIL, 2 usage or input error. The last output line is always RESULT: PASS or
RESULT: FAIL. The checks decide computability only; semantic review stays with a reviewer.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from typing import List, Optional

from .artifacts import check_receipt, check_topology
from .brief import check_brief
from .claims import check_claims
from .contract import check_closeout, check_contract, check_transition
from .core import InputError, Report, as_instant, find_root, load_yaml_file, read_text
from .trust import TIERS, check_trust
from .workspace import check_workspace


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # keep the "last line is RESULT" contract for usage errors too
        self.print_usage(sys.stderr)
        print(f"ERROR: {message}")
        print("RESULT: FAIL")
        raise SystemExit(2)


def _parse_now(text: Optional[str]) -> Optional[dt.datetime]:
    if text is None:
        return None
    instant = as_instant(text)
    if instant is None:
        raise InputError(f"--now must be an ISO 8601 timestamp with an offset, got {text!r}")
    return instant


def _root_for(path: str, explicit: Optional[str]) -> str:
    return os.path.abspath(explicit) if explicit else find_root(path)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="hive-check", description="Mechanical validator for Hive workspaces (standard library only).")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("contract", help="check one contract instance (proposal, status consistency, close-out)")
    p.add_argument("file")
    p.add_argument("--root", help="workspace root used to resolve citations (default: nearest AGENTS.md or .hive)")

    p = sub.add_parser("transition", help="check that NEW is a legal successor of OLD")
    p.add_argument("old")
    p.add_argument("new")

    p = sub.add_parser("closeout", help="check only the close-out (DoD) block of a contract, as a merge gate")
    p.add_argument("file")
    p.add_argument("--root")

    p = sub.add_parser("receipt", help="check a receipt.yaml")
    p.add_argument("file")
    p.add_argument("--root")

    p = sub.add_parser("topology", help="check artifacts/ folders against each domain's RULES.md")
    p.add_argument("workspace", nargs="?", default=".")

    p = sub.add_parser("trust", help="OKF v0.3 trust tier and staleness of knowledge documents")
    p.add_argument("paths", nargs="+")
    p.add_argument("--now", help="ISO 8601 instant to evaluate staleness at (default: the current time)")
    p.add_argument("--min-tier", choices=TIERS, help="fail documents below this tier")
    p.add_argument("--require-generated", action="store_true", help="fail documents without a generated field")

    p = sub.add_parser("brief", help="check the 'What to decide in 5 minutes' section of a review document")
    p.add_argument("file", help="path, or - for standard input")

    p = sub.add_parser("claims", help="detect double claims from run logs and lock markers")
    p.add_argument("workspace", nargs="?", default=".")

    p = sub.add_parser("all", help="run every check over a workspace")
    p.add_argument("workspace", nargs="?", default=".")
    p.add_argument("--now", help="ISO 8601 instant to evaluate staleness at")

    p = sub.add_parser("selftest", help="run the built-in fixture suite (valid and invalid cases per check)")
    p.add_argument("--report", action="store_true", help="print one line per case")
    return parser


def _contract_cmd(args) -> Report:
    report = Report()
    data = load_yaml_file(args.file, report)
    if report.errors:
        return report
    stem = os.path.splitext(os.path.basename(args.file))[0]
    folder = os.path.dirname(os.path.abspath(args.file))
    in_instances = os.path.basename(folder) == "instances"
    return check_contract(data, _root_for(args.file, args.root), args.file,
                          expected_id=stem if in_instances else None,
                          expected_type=os.path.basename(os.path.dirname(folder)) if in_instances else None)


def _transition_cmd(args) -> Report:
    report = Report()
    old = load_yaml_file(args.old, report)
    new = load_yaml_file(args.new, report)
    if report.errors:
        return report
    return check_transition(old, new)


def _closeout_cmd(args) -> Report:
    report = Report()
    data = load_yaml_file(args.file, report)
    if report.errors:
        return report
    if not isinstance(data, dict):
        report.fail(f"{args.file}: top level is not a mapping")
        return report
    prop = data.get("proposal")
    ep = prop.get("evidence_paths") if isinstance(prop, dict) else None
    check_closeout(data.get("closeout"), _root_for(args.file, args.root), report, require_verified=True,
                   evidence_paths=[p for p in ep if isinstance(p, str)] if isinstance(ep, list) and ep else None)
    if report.passed:
        report.ok(f"{args.file}: close-out complete, every row verified, citations resolve")
    return report


def run(argv: List[str]) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "selftest":
        from .selftest import run_selftest

        return run_selftest(verbose=args.report)
    if args.command == "contract":
        report = _contract_cmd(args)
    elif args.command == "transition":
        report = _transition_cmd(args)
    elif args.command == "closeout":
        report = _closeout_cmd(args)
    elif args.command == "receipt":
        report = check_receipt(args.file, _root_for(args.file, args.root))
    elif args.command == "topology":
        report = check_topology(os.path.abspath(args.workspace))
    elif args.command == "trust":
        report = check_trust(args.paths, now=_parse_now(args.now), min_tier=args.min_tier,
                             require_generated=args.require_generated)
    elif args.command == "brief":
        text = sys.stdin.read() if args.file == "-" else read_text(args.file)
        report = check_brief(text, "stdin" if args.file == "-" else args.file)
    elif args.command == "claims":
        report = check_claims(os.path.abspath(args.workspace))
    elif args.command == "all":
        report = check_workspace(os.path.abspath(args.workspace), now=_parse_now(args.now))
    else:  # pragma: no cover - argparse enforces the choices
        raise InputError(f"unknown command {args.command}")
    return report.emit()


def main(argv: Optional[List[str]] = None) -> int:
    try:
        return run(sys.argv[1:] if argv is None else argv)
    except InputError as exc:
        print(f"ERROR: {exc}")
        print("RESULT: FAIL")
        return 2
