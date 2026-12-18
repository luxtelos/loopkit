#!/usr/bin/env python3
"""Pins for push_batch_gate.py. Run: python3 test_push_batch_gate.py
A throwaway git repo on branch `feat/x`; fresh state dir per case. 0 = allowed, 2 = blocked."""
import json, os, subprocess, sys, tempfile

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "push_batch_gate.py")
OK_OUT = "To github.com:o/r.git\n   1a2b3c4..5d6e7f8  feat/x -> feat/x\n"
NEW_OUT = "To github.com:o/r.git\n * [new branch]      feat/x -> feat/x\n"
FAIL_OUT = "ssh: connect to host github.com port 22: Operation timed out\nfatal: Could not read from remote repository.\n"
UPTODATE = "Everything up-to-date\n"


def repo(d):
    subprocess.run(["git", "init", "-q", "-b", "feat/x", d], check=True)
    return d


def call(event, cmd, d, state, out=None, minutes=None):
    if minutes is not None:
        os.makedirs(os.path.join(d, ".loopkit"), exist_ok=True)
        open(os.path.join(d, ".loopkit", "push-batch-minutes"), "w").write(str(minutes))
    payload = {"session_id": "pin", "hook_event_name": event, "cwd": d, "tool_name": "Bash", "tool_input": {"command": cmd}}
    if out is not None:
        payload["tool_response"] = {"stdout": "", "stderr": out, "interrupted": False}
    p = subprocess.run([sys.executable, GATE], input=json.dumps(payload), capture_output=True, text=True,
                       env=dict(os.environ, CLAUDE_CONFIG_DIR=state, CLAUDE_PROJECT_DIR=d))
    return p.returncode


def scenario(first_cmd, first_out, second_cmd, minutes=None):
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as st:
        repo(d)
        call("PreToolUse", first_cmd, d, st, minutes=minutes)
        call("PostToolUse", first_cmd, d, st, out=first_out)
        return call("PreToolUse", second_cmd, d, st, minutes=minutes)


CASES = [
    (2, ("git push github feat/x", OK_OUT, "git push github feat/x"), "second push of the same branch"),
    (2, ("git push -u github feat/x", NEW_OUT, "git push github HEAD"), "new branch, then HEAD"),
    (2, ("git push github feat/x", OK_OUT, "git push"), "no refspec defaults to the current branch"),
    (2, ("git push github feat/x", OK_OUT, "git push https feat/x:feat/x"), "same branch via the other remote"),
    (0, ("git push github feat/x", FAIL_OUT, "git push https feat/x"), "control: a failed push is not counted (retry over HTTPS)"),
    (0, ("git push github feat/x", UPTODATE, "git push github feat/x"), "control: up-to-date pushed nothing"),
    (0, ("git push github feat/x", OK_OUT, "git push github other-branch"), "control: another branch"),
    (0, ("git push github feat/x", OK_OUT, "git status"), "control: not a push"),
    (0, ("git push github feat/x", OK_OUT, "bash loop-commit.sh -m 'push later' -- a.py"), "control: the word push in a message"),
]


def main():
    bad = 0
    for want, (c1, o1, c2), label in CASES:
        got = scenario(c1, o1, c2, minutes=20)
        ok = got == want; bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: {label}")
    got = scenario("git push github feat/x", OK_OUT, "git push github feat/x", minutes=0)
    ok = got == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={got} :: control: window 0 turns the gate off")
    got = scenario("git push github feat/x", OK_OUT, "git push github feat/x")
    ok = got == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={got} :: control: no .loopkit/push-batch-minutes = gate off (opt-in)")
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as st:
        repo(d)
        got = call("PreToolUse", "git push github feat/x", d, st, minutes=20)
    ok = got == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={got} :: control: first push is free")
    p = subprocess.run([sys.executable, GATE], input="]", capture_output=True, text=True)
    ok = p.returncode == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={p.returncode} :: fails open")
    print(f"{'PASS' if not bad else 'FAIL'}: {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
