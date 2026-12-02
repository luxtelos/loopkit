#!/usr/bin/env python3
"""Cases for require_cause_proof.py — a named cause carries Proof: or Guess:.

usage: python3 hooks/test_require_cause_proof.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOK = str(Path(__file__).with_name("require_cause_proof.py"))

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"  (got {got!r}, want {want!r})"))
    if not ok:
        fails += 1


def world(opt_in=None, disabled=()):
    td = tempfile.mkdtemp(prefix="require_cause_proof-")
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


CLAIM = "The report queue stalled. The cause is the connection pool running dry.\n"

print("passive / clean paths:")
w = world()
p = run(w, transcript(w, ("prompt", "x"), ("text", CLAIM)))
check("no cause-words.txt -> passive even on a bare claim", p.returncode, 0)
w = world(opt_in=("cause-words.txt",))
p = run(w, transcript(w, ("prompt", "x"), ("text", "Committed as asked; tests green.")))
check("a message with no cause claim passes", p.returncode, 0)

print("\nthe claim paths:")
w = world(opt_in=("cause-words.txt",))
p = run(w, transcript(w, ("prompt", "x"), ("text", CLAIM)))
check("a bare cause claim blocks", p.returncode, 2)
check("... and quotes the claim back", "connection pool" in p.stderr, True)
p = run(w, transcript(w, ("prompt", "x"),
        ("text", CLAIM + "Proof: pool stats at 14:02 showed 100 of 100 used.\n")))
check("the same claim with Proof: passes", p.returncode, 0)
p = run(w, transcript(w, ("prompt", "x"),
        ("text", CLAIM.replace("The cause is", "Guess: the cause is"))))
check("the same claim labelled Guess: passes", p.returncode, 0)
p = run(w, transcript(w, ("prompt", "x"),
        ("text", "The export failed because the token had expired.\n")))
check("'failed because' is a cause claim too", p.returncode, 2)

p = run(w, transcript(w, ("prompt", "x"),
        ("text", "Pedro wrote \"the root cause is the pooler\" in Slack; I have NOT verified it yet.\n")))
check("a QUOTED cause claim is a mention, not a claim (review R1)", p.returncode, 0)
p = run(w, transcript(w, ("prompt", "x"),
        ("text", CLAIM + "This fix is bulletproof: it holds.\n")))
check("'bulletproof:' does not satisfy the Proof label", p.returncode, 2)

print("\nconfig and kill switch:")
w = world(opt_in=("cause-words.txt",))
(w["root"] / ".loopkit" / "cause-words.txt").write_text("(?i)\\bwent down due to\\b\n")
p = run(w, transcript(w, ("prompt", "x"), ("text", "The site went down due to the cache.\n")))
check("a project-added pattern is honoured", p.returncode, 2)
w = world(opt_in=("cause-words.txt",), disabled=("cause-proof",))
p = run(w, transcript(w, ("prompt", "x"), ("text", CLAIM)))
check("cause-proof in block-disabled.txt turns it off", p.returncode, 0)

print("\ntool mode (chat posts):")
w = world(opt_in=("cause-words.txt",))
tp = transcript(w, ("prompt", "x"))
p = run(w, tp, mode="tool", payload_extra={
    "tool_name": "mcp__team__slack_send_message", "tool_input": {"message": CLAIM}})
check("a bare cause claim in a chat post blocks", p.returncode, 2)
p = run(w, tp, mode="tool", payload_extra={
    "tool_name": "mcp__team__slack_send_message",
    "tool_input": {"message": CLAIM + "Proof: the 14:02 pool stats."}})
check("a chat post with Proof: passes", p.returncode, 0)

print("\nanti-loop:")
w = world(opt_in=("cause-words.txt",))
tp = transcript(w, ("prompt", "x"), ("text", CLAIM))
for i, want in enumerate((2, 2, 0)):
    p = run(w, tp, payload_extra={"stop_hook_active": True})
    check(f"consecutive block {i + 1} exits {want}", p.returncode, want)

print("\n" + ("ALL PASS" if fails == 0 else f"{fails} FAILURE(S)"))
sys.exit(1 if fails else 0)
