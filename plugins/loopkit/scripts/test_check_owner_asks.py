#!/usr/bin/env python3
"""Cases for check-owner-asks.py — a parked ask names what wakes it.

usage: python3 scripts/test_check_owner_asks.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = str(Path(__file__).with_name("check-owner-asks.py"))

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"  (got {got!r}, want {want!r})"))
    if not ok:
        fails += 1


HEADER = "| opened | ask | status | wake_when |\n| --- | --- | --- | --- |\n"


def run(body=None):
    td = tempfile.mkdtemp(prefix="ownerasks-")
    root = Path(td)
    (root / "state").mkdir()
    if body is not None:
        (root / "state" / "owner-asks.md").write_text(body)
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(root)
    return subprocess.run([sys.executable, SCRIPT], capture_output=True,
                          text=True, env=env, timeout=30)


print("opt-in and clean paths:")
p = run(None)
check("no ledger -> exit 0, says how to opt in", p.returncode, 0)
p = run(HEADER + "| 12-01 | write the retrospective | open | owner answers the schema question |\n"
                 "| 12-01 | rotate the burned keys | done |  |\n")
check("open-with-wake and done-without pass", p.returncode, 0)
check("... and the counts are printed", "1 open" in p.stdout, True)

print("\nflags:")
p = run(HEADER + "| 12-01 | finish up to the release | open |  |\n")
check("an open ask with no wake_when flags, exit 1", p.returncode, 1)
check("... names the ask", "finish up to the release" in p.stdout, True)
p = run(HEADER + "| 12-01 | a row | blocked | x |\n")
check("a status outside the four flags", p.returncode, 1)
p = run(HEADER + "| 12-01 | too few cells | open |\n")
check("a malformed row flags", p.returncode, 1)
p = run(HEADER + "| 12-01 | being built now | doing |  |\n")
check("doing needs no wake_when (someone is on it)", p.returncode, 0)

print("\nescaped pipes and summary honesty (second review):")
p = run(HEADER + "| 12-01 | quote a \\| in the ask | open | PR 70 merged |\n")
check("an escaped pipe inside a cell is one cell", p.returncode, 0)
p = run(HEADER + "| 12-01 | broken row | open |  |\n")
check("flags exit 1", p.returncode, 1)
import subprocess as _sp
td2 = tempfile.mkdtemp(prefix="ownerasks-s-")
(Path(td2) / "state").mkdir()
(Path(td2) / "state" / "owner-asks.md").write_text(HEADER + "| 12-01 | broken row | open |  |\n")
_env = dict(os.environ); _env["CLAUDE_PROJECT_DIR"] = td2
p = _sp.run([sys.executable, SCRIPT, "--summary"], capture_output=True, text=True, env=_env, timeout=30)
check("--summary is short but still exits 1 on flags", p.returncode, 1)

print("\n" + ("ALL PASS" if fails == 0 else f"{fails} FAILURE(S)"))
sys.exit(1 if fails else 0)
