"""hive-run: take and release a contract, with a lock that only one process can win.

start  creates tmp/contracts/<id>/.inprocess with O_CREAT|O_EXCL (the filesystem decides the winner),
       optionally flips status ready -> claimed in the contract file, and appends a start event to
       logs/<id>.jsonl.
end    validates the would-be contract, flips status to completed or failed, removes the lock and
       appends an end event.

Scope: one host, one shared filesystem. It is a mechanical single-writer rule, not a distributed lock.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from typing import List, Optional

from . import miniyaml
from .contract import check_contract
from .core import InputError, find_root, nonempty_str, read_text

STAMP = "%Y-%m-%dT%H:%M:%SZ"


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime(STAMP)


def _yaml_scalar(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    text = str(value)
    if re.match(r"^[a-z][a-z0-9-]*$", text) and text not in ("true", "false", "null"):
        return text  # a plain kebab-case word reads better unquoted (status, agent names)
    return json.dumps(text, ensure_ascii=True)


def set_top_level_fields(text: str, updates: dict) -> str:
    """Rewrite top-level `key: value` lines; every key must already exist (the schema declares them)."""
    for key, value in updates.items():
        pattern = re.compile(r"^" + re.escape(key) + r":(?:[ \t].*)?$", re.MULTILINE)
        if not pattern.search(text):
            raise InputError(f"contract file has no top-level '{key}:' line to update")
        text = pattern.sub(lambda _m, k=key, v=value: f"{k}: {_yaml_scalar(v)}", text, count=1)
    return text


def _retry(action, attempts: int = 100, delay: float = 0.05):
    """Run action(); retry on PermissionError. On Windows a file that another process has open cannot be
    replaced or removed for a moment; waiting briefly is the correct response."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay)


def _read_retry(path: str, attempts: int = 100, delay: float = 0.05) -> str:
    """read_text, but ride out the moment on Windows when a concurrent atomic replace makes the file unreadable."""
    for attempt in range(attempts):
        try:
            return read_text(path)
        except InputError:
            if attempt == attempts - 1 or not os.path.lexists(path) and attempt > 10:
                raise
            time.sleep(delay)
    raise InputError(f"cannot read {path}")


def _remove_marker(marker: str) -> None:
    try:
        _retry(lambda: os.remove(marker))
    except FileNotFoundError:
        pass


def _atomic_write(path: str, text: str) -> None:
    tmp_path = f"{path}.hive-tmp-{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    try:
        _retry(lambda: os.replace(tmp_path, path))
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def _paths(root: str, contract_id: str):
    work = os.path.join(root, "tmp", "contracts", contract_id)
    return work, os.path.join(work, ".inprocess"), os.path.join(root, "logs", f"{contract_id}.jsonl")


def _log(log_path: str, event: dict) -> None:
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    line = json.dumps(event, sort_keys=True) + "\n"
    with open(log_path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(line)


def _read_marker(marker: str) -> dict:
    try:
        with open(marker, "r", encoding="utf-8") as handle:
            data = json.loads(handle.read() or "{}")
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def cmd_start(args, root: str) -> int:
    cid = args.contract
    work, marker, log_path = _paths(root, cid)
    contract_text = None
    if args.file:
        contract_text = _read_retry(args.file)
        try:
            data = miniyaml.loads(contract_text)
        except miniyaml.YamlError as exc:
            print(f"ERROR: {args.file}: {exc}")
            return 1
        if not isinstance(data, dict) or data.get("id") != cid:
            print(f"ERROR: {args.file} does not describe contract {cid!r}")
            return 1
        if data.get("status") != "ready":
            print(f"ERROR: contract {cid!r} is {data.get('status')!r}; only a ready contract can be claimed")
            return 1
        report = check_contract(data, root, args.file)
        if not report.passed:
            for message in report.errors:
                print(f"FAIL: {message}")
            print("ERROR: the contract does not pass hive-check; fix it before claiming")
            return 1
        if data.get("human_review_required") is True and not args.human_ok:
            print(f"ERROR: contract {cid!r} has human_review_required: true. Get the human's explicit go-ahead, "
                  "then rerun with --human-ok")
            return 1
    os.makedirs(work, exist_ok=True)
    started = _now()
    try:
        fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        holder = _read_marker(marker)
        print(f"ERROR: contract {cid!r} is already in process (held by {holder.get('agent', 'unknown')!r} "
              f"since {holder.get('started_at', 'unknown')}); one contract has one writer")
        return 1
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"agent": args.agent, "started_at": started, "pid": os.getpid()}))
    try:
        if contract_text is not None:
            try:
                updated = set_top_level_fields(contract_text, {"status": "claimed", "claimed_by": args.agent, "claimed_at": started})
                _atomic_write(args.file, updated)
            except (InputError, OSError) as exc:
                _remove_marker(marker)
                print(f"ERROR: could not record the claim in {args.file}: {exc}")
                return 1
        _log(log_path, {"event": "start", "contract": cid, "agent": args.agent, "timestamp": started, "pid": os.getpid()})
    except BaseException:
        _remove_marker(marker)  # never leave a lock behind when the claim could not be completed
        raise
    print(f"Contract '{cid}' started by {args.agent}")
    print(f"Work directory: {os.path.relpath(work, root).replace(os.sep, '/')}")
    return 0


def cmd_end(args, root: str) -> int:
    cid = args.contract
    work, marker, log_path = _paths(root, cid)
    if not os.path.isfile(marker):
        print(f"ERROR: contract {cid!r} is not in process")
        return 1
    holder = _read_marker(marker)
    if args.agent and holder.get("agent") and holder["agent"] != args.agent:
        print(f"ERROR: contract {cid!r} is held by {holder['agent']!r}, not {args.agent!r}; only the holder can end it")
        return 1
    if args.status == "error" and not nonempty_str(args.error):
        print("ERROR: --status error needs --error with a one-line reason")
        return 2
    final = "completed" if args.status == "success" else "failed"
    if args.file:
        text = _read_retry(args.file)
        updates = {"status": final, "error": None if final == "completed" else args.error}
        try:
            updated = set_top_level_fields(text, updates)
            data = miniyaml.loads(updated)
        except (InputError, miniyaml.YamlError) as exc:
            print(f"ERROR: {args.file}: {exc}")
            return 1
        report = check_contract(data, root, args.file)
        if not report.passed:
            for message in report.errors:
                print(f"FAIL: {message}")
            print("ERROR: the contract would not pass hive-check as "
                  f"{final}; the lock is kept. Fix it (for example add the close-out block) and run end again")
            return 1
        _atomic_write(args.file, updated)
    _remove_marker(marker)
    event = {"event": "end", "contract": cid, "agent": args.agent or holder.get("agent"), "status": args.status,
             "timestamp": _now()}
    if args.error:
        event["error"] = args.error
    _log(log_path, event)
    print(f"Contract '{cid}' ended: {final}")
    return 0


def cmd_status(args, root: str) -> int:
    _, marker, _ = _paths(root, args.contract)
    if os.path.isfile(marker):
        holder = _read_marker(marker)
        print(f"in process: held by {holder.get('agent', 'unknown')!r} since {holder.get('started_at', 'unknown')}")
        return 0
    print("not in process")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hive-run", description="Take and release a contract with a single-writer lock.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "end", "status"):
        p = sub.add_parser(name)
        p.add_argument("--contract", "-c", required=True, help="contract id (the kebab-case id of the instance)")
        p.add_argument("--root", help="workspace root (default: nearest AGENTS.md or .hive, else the current directory)")
        if name in ("start", "end"):
            p.add_argument("--agent", "-a", required=(name == "start"), help="agent name recorded in the lock and the log")
            p.add_argument("--file", "-f", help="contract YAML to update (status, claim fields) and validate")
        if name == "start":
            p.add_argument("--human-ok", action="store_true", help="the human gave the go-ahead for a human_review_required contract")
        if name == "end":
            p.add_argument("--status", "-s", choices=["success", "error"], default="success")
            p.add_argument("--error", "-e", help="one-line reason (required with --status error)")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", args.contract):
        print(f"ERROR: contract id must be kebab-case, got {args.contract!r}")
        return 2
    root = os.path.abspath(args.root) if args.root else find_root(os.getcwd())
    try:
        return {"start": cmd_start, "end": cmd_end, "status": cmd_status}[args.command](args, root)
    except InputError as exc:
        print(f"ERROR: {exc}")
        return 2
