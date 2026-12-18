#!/usr/bin/env python3
"""Pins for issue_close_evidence_gate.py. Run: python3 test_issue_close_evidence_gate.py
Fresh state dir per case. 0 = allowed, 2 = blocked."""
import json, os, subprocess, sys, tempfile

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "issue_close_evidence_gate.py")
PROOF = "Fixed by 4b29d1c; 4b29d1c is an ancestor of github/dev (merge-base --is-ancestor: shipped)"


def run(tool, tin, state, sid="pin"):
    p = subprocess.run([sys.executable, GATE], input=json.dumps({"session_id": sid, "tool_name": tool, "tool_input": tin}),
                       capture_output=True, text=True, env=dict(os.environ, CLAUDE_CONFIG_DIR=state))
    return p.returncode


def bash(c):
    return ("Bash", {"command": c})


CASES = [
    (2, *bash("gh issue close 3801"), "bare close"),
    (2, *bash("gh issue close 3801 -c 'fixed'"), "comment without SHA"),
    (2, *bash("gh issue close 3801 -c 'fixed in 4b29d1c'"), "SHA without the ancestor proof"),
    (2, *bash("gh issue close https://github.com/o/r/issues/3801 --reason completed"), "URL form, completed"),
    (2, "mcp__github__issue_write", {"method": "update", "issue_number": 3801, "state": "closed", "state_reason": "completed"}, "MCP close as completed"),
    (0, *bash(f"gh issue close 3801 -c '{PROOF}'"), "control: SHA + proof in the close comment"),
    (0, *bash("gh issue close 3801 --reason 'not planned'"), "control: not planned"),
    (0, *bash("gh issue close 3801 --duplicate-of 3790"), "control: duplicate"),
    (0, "mcp__github__issue_write", {"method": "update", "issue_number": 3801, "state": "closed", "state_reason": "not_planned"}, "control: MCP not planned"),
    (0, "mcp__github__issue_write", {"method": "update", "issue_number": 3801, "title": "x"}, "control: MCP edit, no close"),
    (0, *bash("gh issue view 3801"), "control: view"),
]


def main():
    bad = 0
    for want, tool, tin, label in CASES:
        with tempfile.TemporaryDirectory() as st:
            got = run(tool, tin, st)
        ok = got == want; bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: {label}")
    # Controls: an evidence comment first unlocks the close of THAT issue, in THIS session only.
    seqs = [
        ([bash(f"gh issue comment 3801 --body '{PROOF}'")], bash("gh issue close 3801"), 0, "gh evidence comment, then bare close"),
        ([("mcp__github__add_issue_comment", {"issue_number": 3801, "body": PROOF})],
         ("mcp__github__issue_write", {"method": "update", "issue_number": 3801, "state": "closed"}), 0, "MCP comment, then MCP close"),
        ([bash("gh issue comment 3801 --body 'working on it'")], bash("gh issue close 3801"), 2, "a comment without evidence unlocks nothing"),
        ([bash(f"gh issue comment 3800 --body '{PROOF}'")], bash("gh issue close 3801"), 2, "evidence on another issue does not count"),
    ]
    for pre, act, want, label in seqs:
        with tempfile.TemporaryDirectory() as st:
            for t, i in pre:
                run(t, i, st)
            got = run(*act, st)
        ok = got == want; bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: control: {label}")
    with tempfile.TemporaryDirectory() as st:
        run(*bash(f"gh issue comment 3801 --body '{PROOF}'"), st, sid="other")
        got = run(*bash("gh issue close 3801"), st, sid="pin")
    ok = got == 2; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=2 got={got} :: control: another session's comment does not unlock")
    print(f"{'PASS' if not bad else 'FAIL'}: {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
