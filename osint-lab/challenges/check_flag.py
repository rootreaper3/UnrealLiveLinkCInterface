#!/usr/bin/env python3
"""Check a submitted flag against the stored SHA-256 hashes.

    lab-flag FLAG{...}            (inside the workstation)
    python3 challenges/check_flag.py FLAG{...}
    python3 challenges/check_flag.py --progress
    python3 challenges/check_flag.py --dry-run FLAG{...}   # check without recording
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HASHES = HERE / "flags.sha256.json"
PROGRESS_CANDIDATES = [Path("/workspace/.progress.json"), HERE.parent / "workspace" / ".progress.json"]


def _progress_file() -> Path:
    for p in PROGRESS_CANDIDATES:
        if p.parent.is_dir():
            return p
    return PROGRESS_CANDIDATES[-1]


def load_progress() -> set[str]:
    p = _progress_file()
    if p.exists():
        return set(json.loads(p.read_text()))
    return set()


def save_progress(done: set[str]) -> None:
    p = _progress_file()
    try:
        p.write_text(json.dumps(sorted(done)))
    except OSError:
        pass


def check(flag: str, hashes: dict[str, str]) -> str | None:
    digest = hashlib.sha256(flag.strip().encode()).hexdigest()
    for challenge, h in hashes.items():
        if h == digest:
            return challenge
    return None


def main(argv: list[str]) -> int:
    hashes = json.loads(HASHES.read_text())
    done = load_progress()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--progress":
        for name in sorted(hashes):
            print(f"  [{'x' if name in done else ' '}] {name}")
        print(f"\n{len(done)}/{len(hashes)} solved")
        return 0
    dry_run = argv[0] == "--dry-run"
    if dry_run:
        argv = argv[1:]
        if not argv:
            print(__doc__)
            return 2
    challenge = check(argv[0], hashes)
    if challenge is None:
        print("Incorrect. Flags look like FLAG{...}; check for typos.")
        return 1
    if dry_run:
        print(f"Correct: {challenge}")
    elif challenge in done:
        print(f"Already solved: {challenge}")
    else:
        done.add(challenge)
        save_progress(done)
        print(f"Correct! Solved {challenge} ({len(done)}/{len(hashes)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
