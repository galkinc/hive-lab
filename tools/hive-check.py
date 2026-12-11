#!/usr/bin/env python3
"""hive-check: mechanical validator for Hive workspaces. Standard library only; Python 3.9+.

Usage: python3 tools/hive-check.py <command> [args]
Commands: contract, transition, closeout, receipt, topology, trust, brief, claims, all, selftest.
Run `python3 tools/hive-check.py --help` for details. Exit 0 PASS, 1 FAIL, 2 usage error.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hivelib.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
