#!/usr/bin/env python3
"""Cases for require_ask_context.py — the ask gate.

Each case runs the hook as Claude Code does: a subprocess, payload on stdin,
a scratch project as CLAUDE_PROJECT_DIR and a scratch TMPDIR, plus a scratch
transcript built entry by entry. Exit 2 is a block, 0 an allow.

The registry-backed branch of ask-precedent (a "Precedent searched:" line
with no recall call behind it) needs a configured .loopkit/memory.json and a
live adapter; these cases cover the unconfigured fall-back (label required,
evidence not checkable), and the evidence branch is guarded fail-open in the
hook. The lie it catches is pinned at the decide() level instead.

usage: python3 hooks/test_require_ask_context.py [path-to-hook]
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOK = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).with_name("require_ask_context.py"))
HERE = Path(__file__).resolve().parent

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"  (got {got!r}, want {want!r})"))
    if not ok:
        fails += 1


def transcript(path: Path, *entries):
    rows = []
    for kind, body in entries:
        if kind == "prompt":
            rows.append({"type": "user", "message": {"role": "user", "content": body}})
        elif kind == "text":
            rows.append({"type": "assistant",
                         "message": {"content": [{"type": "text", "text": body}]}})
        elif kind == "tool":
            name, tool_input = body
            rows.append({"type": "assistant",
                         "message": {"content": [{"type": "tool_use", "name": name,
                                                  "input": tool_input}]}})
        elif kind == "result":
            rows.append({"type": "user",
                         "message": {"content": [{"type": "tool_result", "content": body}]}})
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def run(final_text, *, mode="stop", rules=True, disabled=(), turn=(),
        payload_extra=None, keep=None):
    """One hook run in a fresh scratch world. `keep` reuses a world (anti-loop)."""
    if keep is None:
        td = tempfile.mkdtemp(prefix="askgate-case-")
        root = Path(td) / "proj"
        (root / ".loopkit").mkdir(parents=True)
        (Path(td) / "tmp").mkdir()
        if rules:
            (root / ".loopkit" / "ask-rules.txt").write_text("# on\n")
        if disabled:
            (root / ".loopkit" / "block-disabled.txt").write_text("\n".join(disabled) + "\n")
        keep = {"td": td, "root": root}
    root = keep["root"]
    tp = Path(keep["td"]) / "transcript.jsonl"
    transcript(tp, ("prompt", "work the backlog"), *turn, ("text", final_text))
    payload = {"session_id": "case", "transcript_path": str(tp),
               "cwd": str(root), "stop_hook_active": False}
    payload.update(payload_extra or {})
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(root)
    env["TMPDIR"] = str(Path(keep["td"]) / "tmp")
    p = subprocess.run([sys.executable, HOOK] + ([mode] if mode != "stop" else []),
                       input=json.dumps(payload), capture_output=True,
                       text=True, env=env, timeout=60)
    return p, keep


ASK = ("Shall I merge the release now?\n"
       "What it is: the weekly release train.\nWhy now: the window closes today.\n"
       "If yes I start it; if no it waits a week.\n"
       "Precedent searched: release window rules -> nothing on record.\n")

print("passive and non-question paths:")
p, _ = run("Shall I merge the release now?", rules=False)
check("no ask-rules.txt -> passive, even on a bare ask", p.returncode, 0)
p, _ = run("All tests are green. The work is committed as described.")
check("a statement is not an ask", p.returncode, 0)
p, _ = run("The fix held? Yes - the log shows no repeat since.")
check("a rhetorical question is not an ask", p.returncode, 0)

print("\nask-context + ask-precedent:")
p, _ = run("Shall I merge the release now?")
check("bare ask blocks", p.returncode, 2)
check("... names the missing context", "ask-context" in p.stderr, True)
check("... names the missing precedent line", "ask-precedent" in p.stderr, True)
p, _ = run(ASK)
check("ask with context + precedent line passes", p.returncode, 0)
p, _ = run(ASK.replace("Why now: the window closes today.\n", ""))
check("one missing label still blocks", p.returncode, 2)

print("\nask-lookup:")
look = ("Did you redeploy the dev service at 11:23?\n"
        "What it is: an unexplained deploy.\nWhy now: it changed the running build.\n"
        "If yes I note it; if no I find the trigger.\n"
        "Precedent searched: deploy rules -> nothing.\n")
p, _ = run(look)
check("a lookup-shaped ask without proof blocks", p.returncode, 2)
check("... names ask-lookup", "ask-lookup" in p.stderr, True)
p, _ = run(look + "Checked myself: the deploy event list -> API deploy under your login.\n")
check("the same ask with 'Checked myself:' passes", p.returncode, 0)

print("\nask-fresh-pr:")
stale = ASK + "Also: who merges #4321 after this?\n"
p, _ = run(stale)
check("a PR number with no read this turn blocks", p.returncode, 2)
check("... names the number", "#4321" in p.stderr, True)
p, _ = run(stale, turn=(("tool", ("Bash", {"command": "gh pr view 4321 --json state"})),))
check("same ask after a gh pr view this turn passes", p.returncode, 0)
p, _ = run(stale, turn=(("tool", ("Bash", {"command": "gh pr list --limit 60"})),
                        ("result", '[{"number":4321,"title":"x"}]')))
check("a listing whose RESULT names the number also counts", p.returncode, 0)

print("\nkill switches:")
p, _ = run("Shall I merge the release now?", disabled=("ask-gate",))
check("ask-gate in block-disabled.txt turns everything off", p.returncode, 0)
p, _ = run(ASK + "And who merges #4321?\n",
           disabled=("ask-fresh-pr",))
check("one check can be dropped by name", p.returncode, 0)

print("\nthe first review's three families stay allowed (REJECT of d8d15d9):")
p, _ = run("Split the module into (a) the parser and (b) the renderer.\n"
           "Tests green, nothing waiting on you.\n")
check("an (a)/(b) enumeration with no question is a statement", p.returncode, 0)
p, _ = run("Done. Earlier you asked 'did you redeploy the service?' - yes, I\n"
           "redeployed at 11:02; the deploy log confirms it.\n")
check("answering the owner's quoted lookup is a report", p.returncode, 0)
p, _ = run("Verified the branch. Is it merged? Yes - merged by Pedro at 10:02,\n"
           "nothing left to do.\n")
check("a self-answered question is a report", p.returncode, 0)
p, _ = run("Decide between:\n(a) keep the parser\n(b) split it\nWhich do you want?\n")
check("an (a)/(b) beside an OPEN question still blocks", p.returncode, 2)

print("\nanti-loop (same session, stop_hook_active):")
world = None
for i, want in enumerate((2, 2, 0)):
    p, world = run("Shall I merge the release now?",
                   payload_extra={"stop_hook_active": True}, keep=world)
    check(f"consecutive block {i + 1} exits {want}", p.returncode, want)
p, world = run("Shall I merge the release now?",
               payload_extra={"stop_hook_active": True}, keep=world)
check("after standing aside the counter is re-armed (blocks again)", p.returncode, 2)
p, world = run(ASK, keep=world)
check("a fixed ask passes and resets the counter", p.returncode, 0)
p, world = run("Shall I merge the release now?",
               payload_extra={"stop_hook_active": True}, keep=world)
check("after a reset the gate blocks again", p.returncode, 2)

print("\ntool mode (chat posts):")
def run_tool(tool_name, ti, rules=True):
    td = tempfile.mkdtemp(prefix="askgate-tool-")
    root = Path(td) / "proj"
    (root / ".loopkit").mkdir(parents=True)
    (Path(td) / "tmp").mkdir()
    if rules:
        (root / ".loopkit" / "ask-rules.txt").write_text("# on\n")
    tp = Path(td) / "transcript.jsonl"
    transcript(tp, ("prompt", "post the update"))
    payload = {"session_id": "case", "transcript_path": str(tp), "cwd": str(root),
               "tool_name": tool_name, "tool_input": ti}
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(root)
    env["TMPDIR"] = str(Path(td) / "tmp")
    return subprocess.run([sys.executable, HOOK, "tool"], input=json.dumps(payload),
                          capture_output=True, text=True, env=env, timeout=60)

p = run_tool("mcp__team__slack_send_message", {"message": "Status: all green, nothing waiting."})
check("a status post is not an ask", p.returncode, 0)
p = run_tool("mcp__team__slack_send_message", {"message": "Shall I merge the release now?"})
check("a bare ask in a chat post blocks", p.returncode, 2)
p = run_tool("mcp__team__slack_send_message", {"message": ASK})
check("a chat post carrying its context passes", p.returncode, 0)
p = run_tool("mcp__files__write", {"message": "Shall I merge the release now?"})
check("a non-chat tool is not judged", p.returncode, 0)

print("\ndecide() pins the precedent lie (registry says: no recall ran):")
import importlib.util
spec = importlib.util.spec_from_file_location("askgate", HOOK)
ag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ag)
rules = {"question": ag.QUESTION_PATTERNS, "lookup": ag.LOOKUP_PATTERNS}
empty_turn = {"tool_uses": [], "result_text": ""}
f = ag.decide(ASK, rules, set(), empty_turn, recall=False)
check("precedent line without a real search is a failure", any("ask-precedent" in x for x in f), True)
f = ag.decide(ASK, rules, set(), empty_turn, recall=True)
check("precedent line with a real search passes", f, [])
f = ag.decide(ASK, rules, set(), empty_turn, recall=None)
check("no registry -> the line alone is accepted", f, [])

print("\n" + ("ALL PASS" if fails == 0 else f"{fails} FAILURE(S)"))
sys.exit(1 if fails else 0)
