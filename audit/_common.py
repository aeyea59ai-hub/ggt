"""Shared setup for the audit scripts.

The strategies and the ``btcscalp`` engine under audit live on the open PR
branches (`copilot/fix-github-actions-job`), not on this audit branch.  Point
``BTCSCALP_ROOT`` at a checkout of that branch, e.g.::

    git worktree add --detach /tmp/src origin/copilot/fix-github-actions-job
    BTCSCALP_ROOT=/tmp/src python audit/lookahead_test.py

If the branches are ever merged, the repository root becomes the default and no
environment variable is needed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# window used by the committed August-2026 report, kept so audit runs stay
# comparable with the baseline they are auditing
START = "2026-07-15"
END = "2026-08-22"
TRADE_START = "2026-08-01"
BASELINE_SEED = 314


def btcscalp_root() -> Path:
    """Locate a checkout that contains the ``btcscalp`` package and ``strategies/``."""
    candidates = []
    env = os.environ.get("BTCSCALP_ROOT")
    if env:
        candidates.append(Path(env))
    repo_root = Path(__file__).resolve().parent.parent
    candidates.extend([repo_root, Path("/tmp/src")])

    for path in candidates:
        if (path / "btcscalp").is_dir() and (path / "strategies").is_dir():
            return path

    raise SystemExit(
        "Could not find the btcscalp package.\n"
        "Set BTCSCALP_ROOT to a checkout of the branch under audit, e.g.\n"
        "  git worktree add --detach /tmp/src origin/copilot/fix-github-actions-job\n"
        "  BTCSCALP_ROOT=/tmp/src python audit/<script>.py"
    )


ROOT = btcscalp_root()
STRATEGY_DIR = str(ROOT / "strategies")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
