#!/usr/bin/env python3
"""Cases for no_repeat_tail.py — an open question is asked once per silence.

usage: python3 hooks/test_no_repeat_tail.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOK = str(Path(__file__).with_name("no_repeat_tail.py"))

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"  (got {got!r}, want {want!r})"))
    if not ok:
        fails += 1


def world(opt_in=None, disabled=()):
    td = tempfile.mkdtemp(prefix="no_repeat_tail-")
    root = Path(td) / "proj"
    (root / ".loopkit").mkdir(parents=True)
    (Path(td) / "tmp").mkdir()
    for f in (opt_in or ()):
        (root / ".loopkit" / f).write_text("# on\n")
    if disabled:
        (root / ".loopkit" / "block-disabled.txt").write_text("\n".join(disabled) + "\n")
    return {"td": td, "root": root}


def transcript(w, *entries):
    rows = []
    for kind, body in entries:
        if kind == "prompt":
            rows.append({"type": "user", "message": {"role": "user", "content": body}})
        elif kind == "refire":
            rows.append({"type": "user", "isMeta": True,
                         "message": {"role": "user", "content": body}})
        elif kind == "text":
            rows.append({"type": "assistant",
                         "message": {"content": [{"type": "text", "text": body}]}})
    tp = Path(w["td"]) / "transcript.jsonl"
    tp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return tp


def run(w, tp, mode=None, payload_extra=None):
    payload = {"session_id": "case", "transcript_path": str(tp),
               "cwd": str(w["root"]), "stop_hook_active": False}
    payload.update(payload_extra or {})
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(w["root"])
    env["TMPDIR"] = str(Path(w["td"]) / "tmp")
    return subprocess.run([sys.executable, HOOK] + ([mode] if mode else []),
                          input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=60)


Q = "Who merges the release PR?\nContext here.\n"

print("passive path:")
w = world()
tp = transcript(w, ("prompt", "x"), ("text", Q))
check("no ask-rules.txt -> passive", run(w, tp).returncode, 0)

print("\nfirst ask, repeat, and the human reset:")
w = world(opt_in=("ask-rules.txt",))
tp1 = transcript(w, ("prompt", "tick"), ("text", Q))
check("first ask is allowed and remembered", run(w, tp1).returncode, 0)
tp2 = transcript(w, ("prompt", "tick"), ("text", "Status note.\n"), ("refire", "continue"), ("text", Q))
p = run(w, tp2)
check("the same question with no human since blocks", p.returncode, 2)
check("... and prescribes the one-line tail", "still open" in p.stderr, True)
tp3 = transcript(w, ("prompt", "tick"), ("refire", "continue"),
                 ("text", "1 question still open.\n"))
check("the one-line tail itself passes", run(w, tp3).returncode, 0)
tp4 = transcript(w, ("prompt", "tick"), ("prompt", "the team does"), ("text", Q))
check("after a human speaks the question may be re-asked", run(w, tp4).returncode, 0)
tp5 = transcript(w, ("prompt", "tick"), ("prompt", "the team does"),
                 ("text", "WHO   merges the release pr???\n"))
check("spacing, case and punctuation do not make it new", run(w, tp5).returncode, 2)

print("\na different question is not a repeat:")
tp6 = transcript(w, ("prompt", "tick"), ("prompt", "answered"),
                 ("text", "Shall I start the deploy checklist?\n"))
check("a new question is allowed", run(w, tp6).returncode, 0)

print("\nmentions and digits (second review R2, R3):")
w2 = world(opt_in=("ask-rules.txt",))
tpm = transcript(w2, ("prompt", "x"),
                 ("text", "The parked ask:\n> Who merges the release PR?\nStill parked.\n"))
check("a block-quoted mention is not remembered", run(w2, tpm).returncode, 0)
tpg = transcript(w2, ("prompt", "x"), ("refire", "go"), ("text", Q))
check("the later GENUINE first ask is not a repeat", run(w2, tpg).returncode, 0)
w3 = world(opt_in=("ask-rules.txt",))
run(w3, transcript(w3, ("prompt", "x"), ("text", "Shall I close ticket #3674?\n")))
tpd = transcript(w3, ("prompt", "x"), ("refire", "go"),
                 ("text", "Shall I close ticket #9999?\n"))
check("different ticket numbers are different questions", run(w3, tpd).returncode, 0)
tpd2 = transcript(w3, ("prompt", "x"), ("refire", "go"),
                  ("text", "Shall I close ticket #3674?\n"))
check("the SAME number repeated still blocks", run(w3, tpd2).returncode, 2)

print("\nkill switch and anti-loop:")
w = world(opt_in=("ask-rules.txt",), disabled=("no-repeat",))
tp = transcript(w, ("prompt", "x"), ("text", Q))
run(w, tp)
check("no-repeat in block-disabled.txt turns it off", run(w, tp).returncode, 0)
w = world(opt_in=("ask-rules.txt",))
run(w, transcript(w, ("prompt", "x"), ("text", Q)))
tpr = transcript(w, ("prompt", "x"), ("refire", "go"), ("text", Q))
for i, want in enumerate((2, 2, 0)):
    p = run(w, tpr, payload_extra={"stop_hook_active": True})
    check(f"consecutive block {i + 1} exits {want}", p.returncode, want)

print("\n" + ("ALL PASS" if fails == 0 else f"{fails} FAILURE(S)"))
sys.exit(1 if fails else 0)
