#!/usr/bin/env python3
"""E4: does the single-writer rule hold when several processes claim one contract at once? (ONE HOST ONLY)

Method: for each round, 8 processes are released together from a barrier and each runs `hive-run start` on the
same ready contract. Exactly one must win. Afterwards the log must contain one start event and
`hive-check claims` must pass. Further cases: a crash between taking the lock and recording the claim, a crash
while holding a claimed contract, and a claim made by editing the YAML by hand.

Not tested, by design of this experiment: writers on different machines, network file systems, a holder that
dies while working. Those are listed as open in the experiment log.

Run: python3 experiments/e4-double-claim/run.py [rounds]
"""

import json
import multiprocessing
import os
import platform
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(os.path.join(HERE, "..", "..", "tools"))
sys.path.insert(0, TOOLS)

from hivelib import runner  # noqa: E402
from hivelib import selftest as fx  # noqa: E402

PROCESSES = 8


def quiet_main(argv):
    import contextlib
    import io

    with contextlib.redirect_stdout(io.StringIO()):
        return runner.main(argv)


def contender(barrier, queue, argv):
    import contextlib
    import io

    barrier.wait()
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = runner.main(argv)
    queue.put((argv[argv.index("--agent") + 1], code, buffer.getvalue().strip().splitlines()[0] if buffer.getvalue().strip() else ""))


def one_round(ws, name, with_file=True):
    path = fx.contract_path(ws, name)
    data = fx.base_contract("ready")
    data["id"] = name
    fx.write(path, fx.to_yaml(data))
    barrier = multiprocessing.Barrier(PROCESSES)
    queue = multiprocessing.Queue()
    procs = []
    for n in range(PROCESSES):
        argv = ["start", "--contract", name, "--agent", f"agent-{n}", "--root", ws]
        if with_file:
            argv += ["--file", path]
        proc = multiprocessing.Process(target=contender, args=(barrier, queue, argv))
        proc.start()
        procs.append(proc)
    results = [queue.get(timeout=60) for _ in procs]
    for proc in procs:
        proc.join()
    winners = [agent for agent, code, _ in results if code == 0]
    reasons = {}
    for _, code, message in results:
        if code != 0:
            kind = "lock held" if "already in process" in message else ("status check" if "only a ready contract" in message else message[:60])
            reasons[kind] = reasons.get(kind, 0) + 1
    with open(os.path.join(ws, "logs", f"{name}.jsonl"), encoding="utf-8") as handle:
        starts = [json.loads(line) for line in handle if line.strip()]
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    holder_in_yaml = [l.split(":", 1)[1].strip() for l in text.splitlines() if l.startswith("claimed_by:")][0]
    if not with_file:
        holder_in_yaml = winners[0] if winners else None  # the YAML is not touched without --file
    return winners, len(starts), starts[0]["agent"] if starts else None, holder_in_yaml, reasons


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    started = time.time()
    bad_rounds = []
    winner_counts = {}
    refusal_reasons = {"with --file": {}, "lock only": {}}
    lock_only_winners = {}
    lock_only_bad = []
    with tempfile.TemporaryDirectory(prefix="hive-e4-") as td:
        ws = fx.make_workspace(os.path.join(td, "ws"))
        for number in range(rounds):
            name = f"race-{number:03d}"
            winners, starts, logged, in_yaml, reasons = one_round(ws, name)
            for kind, count in reasons.items():
                refusal_reasons["with --file"][kind] = refusal_reasons["with --file"].get(kind, 0) + count
            winner_counts[len(winners)] = winner_counts.get(len(winners), 0) + 1
            consistent = len(winners) == 1 and starts == 1 and logged == winners[0] and in_yaml == winners[0]
            if not consistent:
                bad_rounds.append((name, winners, starts, logged, in_yaml))
        code_claims, out_claims = fx.run_cli(["claims", ws])
        lock_ws = fx.make_workspace(os.path.join(td, "lock-only"))
        for number in range(rounds):
            name = f"lock-{number:03d}"
            winners, starts, logged, in_yaml, reasons = one_round(lock_ws, name, with_file=False)
            for kind, count in reasons.items():
                refusal_reasons["lock only"][kind] = refusal_reasons["lock only"].get(kind, 0) + count
            lock_only_winners[len(winners)] = lock_only_winners.get(len(winners), 0) + 1
            if not (len(winners) == 1 and starts == 1 and logged == winners[0]):
                lock_only_bad.append((name, winners, starts, logged))

        # crash point 1: lock taken, claim never recorded in the contract file
        data = fx.base_contract("ready")
        data["id"] = "crash-before-claim"
        fx.write(fx.contract_path(ws, "crash-before-claim"), fx.to_yaml(data))
        marker = os.path.join(ws, "tmp", "contracts", "crash-before-claim", ".inprocess")
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        with open(marker, "w", encoding="utf-8") as handle:
            handle.write("{}")
        # remove the race contracts so only the crash case is judged
        crash_ws = fx.make_workspace(os.path.join(td, "crash"))
        fx.write(fx.contract_path(crash_ws, "crash-before-claim"), fx.to_yaml(data))
        crash_marker = os.path.join(crash_ws, "tmp", "contracts", "crash-before-claim", ".inprocess")
        os.makedirs(os.path.dirname(crash_marker), exist_ok=True)
        with open(crash_marker, "w", encoding="utf-8") as handle:
            handle.write("{}")
        code_crash1, out_crash1 = fx.run_cli(["claims", crash_ws])

        # crash point 2: a claimed contract whose holder died while working (lock, log and claim all present)
        crash2 = fx.make_workspace(os.path.join(td, "crash2"))
        data2 = fx.base_contract("ready")
        data2["id"] = "holder-died"
        fx.write(fx.contract_path(crash2, "holder-died"), fx.to_yaml(data2))
        quiet_main(["start", "--contract", "holder-died", "--agent", "agent-x", "--file",
                     fx.contract_path(crash2, "holder-died"), "--root", crash2])
        code_crash2, out_crash2 = fx.run_cli(["claims", crash2])
        second = quiet_main(["start", "--contract", "holder-died", "--agent", "agent-y", "--file",
                              fx.contract_path(crash2, "holder-died"), "--root", crash2])

        # a hand-edited claim has no lock
        hand = fx.make_workspace(os.path.join(td, "hand"))
        data3 = fx.base_contract("claimed")
        data3["id"] = "hand-claimed"
        fx.write(fx.contract_path(hand, "hand-claimed"), fx.to_yaml(data3))
        code_hand, out_hand = fx.run_cli(["claims", hand])

    print("# E4 result: double claim on one host")
    print()
    print(f"- date: {time.strftime('%Y-%m-%d')}")
    print(f"- environment: Python {platform.python_version()} on {platform.system()} {platform.release()}; "
          f"{multiprocessing.cpu_count()} logical CPUs")
    print(f"- command: `python3 experiments/e4-double-claim/run.py {rounds}`")
    print(f"- run time: {time.time() - started:.1f} s")
    print()
    print("## Simultaneous claims")
    print()
    print(f"- rounds: {rounds}; contenders per round: {PROCESSES} (released together from a barrier); "
          f"claim attempts: {rounds * PROCESSES}")
    print(f"- winners per round (number of rounds): {dict(sorted(winner_counts.items()))}")
    print(f"- rounds where the log, the contract file and the winner all agree on exactly one holder: "
          f"{rounds - len(bad_rounds)} of {rounds}")
    for item in bad_rounds[:5]:
        print(f"  - inconsistent: {item}")
    print(f"- why the {PROCESSES - 1} losers were refused in the with --file rounds: {refusal_reasons['with --file']}")
    print("  (a loser that reads the file after the winner updated it is stopped by the status check; the rest by the lock)")
    print()
    print(f"- lock-only rounds (no --file, so the lock is the only arbiter): {rounds} rounds, {rounds * PROCESSES} attempts")
    print(f"- winners per round (number of rounds): {dict(sorted(lock_only_winners.items()))}")
    print(f"- refusal reasons: {refusal_reasons['lock only']}")
    print(f"- `hive-check claims` after all rounds: {out_claims.strip().splitlines()[-1]}")
    print()
    print("## Failure cases")
    print()
    print("| Case | `hive-check claims` | Detected? |")
    print("| :-- | :-- | :-- |")
    print(f"| crash after the lock, before the claim is recorded (simulated by creating the marker) | "
          f"exit {code_crash1}, {'stale lock reported' if 'stale lock' in out_crash1 else 'no report'} | "
          f"{'yes' if code_crash1 == 1 else 'NO'} |")
    print(f"| holder died while working (claimed, lock, log present) | exit {code_crash2} | "
          f"{'no: indistinguishable from a live holder' if code_crash2 == 0 else 'yes'} |")
    print(f"| a second claim on that contract is refused | exit {second} | {'yes' if second == 1 else 'NO'} |")
    print(f"| claim made by editing the YAML by hand (no lock) | exit {code_hand}, "
          f"{'note printed' if 'without a lock marker' in out_hand else 'no note'} | "
          f"{'not prevented; noted only' if code_hand == 0 else 'rejected'} |")
    print()
    ok = (not bad_rounds and not lock_only_bad and winner_counts == {1: rounds} and lock_only_winners == {1: rounds} and code_claims == 0 and code_crash1 == 1
          and code_crash2 == 0 and second == 1 and code_hand == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
