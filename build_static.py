#!/usr/bin/env python3
"""Generate the static JSON feed deployed with GitHub Pages."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import server


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the GitHub Pages intelligence feed")
    parser.add_argument("--output", default="intel.json", help="output JSON path")
    parser.add_argument("--fallback", help="existing JSON retained if every source is offline")
    args = parser.parse_args()

    output = Path(args.output)
    fallback = Path(args.fallback) if args.fallback else None
    snapshot = server.collect_snapshot()
    snapshot["refresh_seconds"] = 900

    if snapshot["health"] == "offline" and fallback and fallback.exists():
        output.parent.mkdir(parents=True, exist_ok=True)
        if fallback.resolve() != output.resolve():
            shutil.copyfile(fallback, output)
        print(f"All live sources failed; retained fallback feed at {output}")
        return 0

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {output}: {snapshot['health']}, "
        f"{len(snapshot['incidents'])} incidents, {len(snapshot['news'])} news items"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
