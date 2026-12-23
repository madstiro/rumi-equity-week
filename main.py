"""Sandbox entrypoint for the predicted-stocks-week-01 entry.

The make.fun grader runs this file offline in a network-isolated
container with the repository mounted at /bot. Its only job is to hand
the grader the bind-by-receipt file unchanged: copy PREDICTED.json from
the repository root to /output/PREDICTED.json, byte for byte, so the
signed receipt inside stays exactly as predicted.gg issued it.

The live trading strategy itself lives in bot.py and runs on the
entrant's own machine during NYSE sessions; nothing here trades.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

SOURCE = Path("/bot/PREDICTED.json")
DESTINATION = Path("/output/PREDICTED.json")


def main() -> int:
    if not SOURCE.is_file():
        print(f"missing bind file: {SOURCE}", file=sys.stderr)
        return 1
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    # copyfile (not copy2): content only, no metadata games; the bytes
    # must be identical across the grader's two verification runs.
    shutil.copyfile(SOURCE, DESTINATION)
    print(f"copied {SOURCE} -> {DESTINATION} ({DESTINATION.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
