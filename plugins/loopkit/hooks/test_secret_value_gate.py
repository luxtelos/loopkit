#!/usr/bin/env python3
"""Pins for secret_value_gate.py. Run: python3 test_secret_value_gate.py
Token-shaped strings are built at run time, so this file itself carries no value. 0 = allowed, 2 = blocked."""
import json, os, subprocess, sys

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "secret_value_gate.py")
GHP = "gh" + "p_" + "A1b2C3d4" * 5
PAT = "github" + "_pat_" + "11ABCDEFG0" * 7
WHSEC = "wh" + "sec_" + "Zx9Yw8Vu7Ts6Rq5Po4Nm3Lk2"
SKLIVE = "sk" + "_live_" + "51Hq2xZ" + "a" * 20
SKTEST = "sk" + "_test_" + "51Hq2xZ" + "a" * 20
AKIA = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
PEM = "-----BEGIN " + "PRIVATE KEY-----\nMIIB\n-----END PRIVATE KEY-----"


def run(tool, tin):
    p = subprocess.run([sys.executable, GATE], input=json.dumps({"session_id": "pin", "tool_name": tool, "tool_input": tin}),
                       capture_output=True, text=True)
    return p.returncode


CASES = [
    (2, "Write", {"file_path": "/r/docs/runbook.md", "content": f"token: {GHP}"}, "GitHub token in a runbook"),
    (2, "Edit", {"file_path": "/r/CLAUDE.md", "old_string": "x", "new_string": f"use {PAT}"}, "fine-grained PAT in CLAUDE.md"),
    (2, "MultiEdit", {"file_path": "/r/a.env.example", "edits": [{"old_string": "a", "new_string": f"STRIPE_WEBHOOK_SECRET={WHSEC}"}]}, "whsec in MultiEdit"),
    (2, "Bash", {"command": f"gh pr create --title t --body 'key {SKLIVE}'"}, "live Stripe key in a PR body"),
    (2, "mcp__slack__slack_send_message", {"channel_id": "C1", "text": f"here is the key {AKIA}"}, "AWS key id in a Slack message"),
    (2, "Write", {"file_path": "/r/k.pem", "content": PEM}, "private key block"),
    (2, "Bash", {"command": "echo $CODEX_GITHUB_PAT"}, "echo a PAT"),
    (2, "Bash", {"command": "echo \"token=${GH_TOKEN}\""}, "echo a token in braces"),
    (2, "Bash", {"command": "printenv STRIPE_SECRET_KEY"}, "printenv a secret"),
    (2, "Bash", {"command": "printf '%s' \"$DESCOPE_MANAGEMENT_KEY\" | pbcopy"}, "printf a management key"),
    (0, "Write", {"file_path": "/r/tests/a.test.ts", "content": f"const k = '{SKTEST}'"}, "control: Stripe test key"),
    (0, "Write", {"file_path": "/r/docs/x.md", "content": "set CODEX_GITHUB_PAT in your shell; never print it"}, "control: naming the variable"),
    (0, "Bash", {"command": "[ -n \"$CODEX_GITHUB_PAT\" ] && echo set"}, "control: presence test"),
    (0, "Bash", {"command": "echo ${#CODEX_GITHUB_PAT}"}, "control: length"),
    (0, "Bash", {"command": "echo ${GH_TOKEN:+set}"}, "control: :+ presence"),
    (0, "Bash", {"command": "git -c credential.helper= -c 'credential.helper=!f() { echo username=x-access-token; echo \"password=$CODEX_GITHUB_PAT\"; }; f' fetch https://github.com/o/r.git dev"},
     "control: the sanctioned git credential helper"),
    (0, "Bash", {"command": "GH_TOKEN=$CODEX_GITHUB_PAT gh api user --jq .login"}, "control: passing a token to a program"),
    (0, "Bash", {"command": "echo $HOME"}, "control: echo a harmless var"),
    (0, "Read", {"file_path": "/r/.env"}, "control: reads are another hook's job"),
]


def main():
    bad = 0
    for want, tool, tin, label in CASES:
        got = run(tool, tin)
        ok = got == want; bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: {label}")
    p = subprocess.run([sys.executable, GATE], input="x", capture_output=True, text=True)
    ok = p.returncode == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={p.returncode} :: fails open")
    print(f"{'PASS' if not bad else 'FAIL'}: {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
