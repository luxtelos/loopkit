#!/usr/bin/env python3
"""check-owner-asks.py — every parked owner ask names what will wake it.

The failure this answers to, from a downstream 7-day retrospective: the
owner asked for a piece of work and it sat for five days as a "blocked" row
no process ever re-read; 109 rows were blocked that day, none with a wake-up
condition. "Later" without a testable condition is how an ask gets lost.

The ledger is <project>/state/owner-asks.md: one markdown table, one row per
ask the owner made in chat —

  | opened | ask (the owner's words, short) | status | wake_when |

  status     open (nobody on it) | doing | done | dropped
  wake_when  a condition a script or reader can test ("PR 68 merged",
             "after the 5.12 deploy", "owner answers the schema question").
             Required while the ask is open and nobody is working on it.

This checker reads the ledger and flags:
  * an open ask with an empty wake_when,
  * a status outside the four above,
  * a row with the wrong number of cells.

loop-next.sh runs it at the top of every tick when the ledger exists, so a
parked ask is re-read at least once per tick instead of never. Exit 1 when
something is flagged (the caller decides whether that blocks), 0 otherwise,
including when no ledger exists — a project opts in by creating the file.

usage: check-owner-asks.py [--file state/owner-asks.md] [--summary]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

STATUSES = ("open", "doing", "done", "dropped")


def parse_rows(text: str) -> list[dict]:
    rows = []
    for i, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if not s.startswith("|"):
            continue
        # Split on UNESCAPED pipes only: an ask quoting "a \| b" is one cell.
        cells = [c.replace("\\|", "|").strip()
                 for c in re.split(r"(?<!\\)\|", s.strip("|"))]
        if not cells or set("".join(cells)) <= set("-: "):
            continue  # the separator row
        if cells[0].lower() in ("opened", "date"):
            continue  # the header row
        rows.append({"line": i, "cells": cells})
    return rows


def judge(rows: list[dict]) -> tuple[list[str], dict]:
    flags: list[str] = []
    counts = {s: 0 for s in STATUSES}
    for r in rows:
        c = r["cells"]
        if len(c) != 4:
            flags.append(f"line {r['line']}: {len(c)} cells, want 4 (opened | ask | status | wake_when)")
            continue
        opened, ask, status, wake = c
        status = status.lower()
        if status not in STATUSES:
            flags.append(f"line {r['line']}: unknown status {status!r} (use open|doing|done|dropped)")
            continue
        counts[status] += 1
        if status == "open" and not wake:
            flags.append(
                f"line {r['line']}: OPEN ask with no wake_when — \"{ask[:60]}\"."
                " Name what will wake it, or it is lost."
            )
    return flags, counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=None)
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args()
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    path = Path(args.file) if args.file else root / "state" / "owner-asks.md"
    if not path.exists():
        print(f"OWNER ASKS: no {path.name} (create it from the template to opt in).")
        return 0
    try:
        rows = parse_rows(path.read_text(encoding="utf-8"))
    except OSError as e:
        print(f"OWNER ASKS: could not read {path}: {e}", file=sys.stderr)
        return 1  # a checker that cannot read its source fails, never "clean"
    flags, counts = judge(rows)
    live = counts["open"] + counts["doing"]
    print(f"OWNER ASKS: {counts['open']} open, {counts['doing']} doing"
          f" (done {counts['done']}, dropped {counts['dropped']})")
    if args.summary:
        # Short output, honest exit: a summary that says 0 while rows are
        # broken is the "clean while unreadable" class all over again.
        return 1 if flags else 0
    for f in flags:
        print("  FLAG " + f)
    if flags:
        print(f"  -> {len(flags)} flagged. An open ask without wake_when does not survive the week.")
        return 1
    if live:
        print("  every live ask names its wake condition.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
