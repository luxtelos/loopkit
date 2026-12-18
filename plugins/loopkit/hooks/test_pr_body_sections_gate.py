#!/usr/bin/env python3
"""Pins for pr_body_sections_gate.py. Run: python3 test_pr_body_sections_gate.py
Each case gets a fresh project dir. 0 = allowed, 2 = blocked."""
import json, os, subprocess, sys, tempfile

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pr_body_sections_gate.py")
CFG = "# example project\nrepo: example-org/app\n^##\\s+Tickets\\b\n(Fixes|Part of)\\s+#\\d+\n"
GOOD = "## Summary\nx\n\n## Tickets\nFixes #3801\nPart of #3549\n"


def run(tool, tin, proj, cfg=CFG):
    if cfg is not None:
        os.makedirs(os.path.join(proj, ".loopkit"), exist_ok=True)
        open(os.path.join(proj, ".loopkit", "pr-body-sections.txt"), "w").write(cfg)
    env = dict(os.environ, CLAUDE_PROJECT_DIR=proj)
    p = subprocess.run([sys.executable, GATE], input=json.dumps({"session_id": "pin", "cwd": proj, "tool_name": tool, "tool_input": tin}),
                       capture_output=True, text=True, env=env)
    return p.returncode


def bash(c):
    return ("Bash", {"command": c})


CASES = [
    (2, *bash("gh pr create --base dev --title t --body 'just words'"), "body with no Tickets"),
    (2, *bash("gh pr create --base dev --title t --body '## Tickets\nnothing'"), "Tickets heading but no reference"),
    (2, *bash("gh pr create --base dev --title t --fill"), "--fill gives no Tickets"),
    (2, *bash("gh pr create --base dev --title t"), "no body at all"),
    (2, *bash("gh pr create --title t --body-file - <<'EOF'\n## Summary\nx\nEOF"), "heredoc body missing Tickets"),
    (2, *bash("cd /x && GH_TOKEN=$T gh pr create -t t -b 'no refs'"), "env prefix and cd"),
    (2, *bash("gh pr edit 12 --body 'rewritten without refs'"), "edit that drops Tickets"),
    (2, "mcp__github__create_pull_request", {"owner": "example-org", "repo": "app", "title": "t", "body": "x"}, "MCP create without Tickets"),
    (0, *bash("gh pr create --base dev --title t --body '" + GOOD + "'"), "control: good body"),
    (0, *bash("gh pr create --title t --body-file - <<'EOF'\n" + GOOD + "EOF"), "control: good heredoc body"),
    (0, *bash("gh pr edit 12 --add-label x"), "control: edit without a body"),
    (0, *bash("gh pr create --repo example-org/other --title t --body 'plugin change'"), "control: another repo is out of scope"),
    (0, *bash("gh pr create --title t --body \"$(cat body.md)\""), "control: body built at run time is not judged"),
    (0, *bash("gh pr view 12 --json body"), "control: view"),
    (0, *bash("git commit -m 'gh pr create --body x'"), "control: text in a commit message"),
    (0, "mcp__github__create_pull_request", {"owner": "example-org", "repo": "app", "title": "t", "body": GOOD}, "control: MCP good body"),
    (0, "mcp__github__update_pull_request", {"owner": "example-org", "repo": "app", "pullNumber": 1, "title": "t"}, "control: MCP update without body"),
]


def main():
    bad = 0
    for want, tool, tin, label in CASES:
        with tempfile.TemporaryDirectory() as proj:
            got = run(tool, tin, proj)
        ok = got == want; bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: {label}")
    with tempfile.TemporaryDirectory() as proj:
        got = run("Bash", {"command": "gh pr create --title t --body x"}, proj, cfg=None)
    ok = got == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={got} :: control: no config = passive")
    with tempfile.TemporaryDirectory() as proj:
        open(os.path.join(proj, "body.md"), "w").write(GOOD)
        got = run("Bash", {"command": "gh pr create --title t --body-file body.md"}, proj)
        open(os.path.join(proj, "bad.md"), "w").write("no refs")
        got2 = run("Bash", {"command": "gh pr create --title t -F bad.md"}, proj)
    ok = got == 0 and got2 == 2; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0/2 got={got}/{got2} :: body file read from the cwd")
    p = subprocess.run([sys.executable, GATE], input="{", capture_output=True, text=True)
    ok = p.returncode == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={p.returncode} :: fails open")
    print(f"{'PASS' if not bad else 'FAIL'}: {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
