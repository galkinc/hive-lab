#!/bin/sh
# 0001: adopt a workspace that predates .hive/ (the v0 pattern, or a hand-rolled layout).
# Idempotent. Prints what it found; changes nothing in files you own.
# Environment: HIVE_WORKSPACE, HIVE_SOURCE, HIVE_DRY_RUN, HIVE_FROM_SCHEMA, HIVE_TO_SCHEMA.
set -eu

ws=${HIVE_WORKSPACE:?HIVE_WORKSPACE is required}

[ -f "$ws/AGENTS.md" ] || exit 0          # fresh workspace: nothing to adopt
[ ! -f "$ws/.hive/version" ] || exit 0    # already adopted

echo "adopting an existing workspace: AGENTS.md is yours and stays untouched"
if grep -qi 'never add .*status.* field' "$ws/AGENTS.md" 2>/dev/null; then
    echo "NOTE: your AGENTS.md forbids status fields (pattern v0). Pattern v1 allows them when hive-check topology"
    echo "      guards them against the folder. Compare with .hive/pattern/agents-template.md and decide per domain."
fi
if ! grep -q 'hive-run' "$ws/AGENTS.md" 2>/dev/null; then
    echo "NOTE: your AGENTS.md does not mention hive-run. Claims should go through tools/hive-run.py so that a second"
    echo "      writer is refused (see .hive/pattern/concurrency.md)."
fi
if [ -d "$ws/contracts" ] && ! ls "$ws"/contracts/*/instances/*.yaml >/dev/null 2>&1; then
    echo "NOTE: no contracts/<type>/instances/*.yaml found. hive-check expects instances there; move or copy yours."
fi
exit 0
