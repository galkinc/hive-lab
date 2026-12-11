#!/usr/bin/env python3
"""hive-run: take and release a contract with a single-writer lock. Standard library only; Python 3.9+.

Usage:
  python3 tools/hive-run.py start --contract <id> --agent <name> [--file contracts/<type>/instances/<id>.yaml]
  python3 tools/hive-run.py end   --contract <id> [--status success|error --error "..."] [--file ...]
  python3 tools/hive-run.py status --contract <id>
Exit 0 ok, 1 refused (already in process, not ready, would fail validation), 2 usage error.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hivelib.runner import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
