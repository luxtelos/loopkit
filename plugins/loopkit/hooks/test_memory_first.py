#!/usr/bin/env python3
"""Pins for memory_first.py. Run: python3 test_memory_first.py

Each case feeds one PreToolUse payload to the gate in a fresh state dir (no
memory queries recorded), so exit 0 = exempt and exit 2 = gated. The project
dir is opted in (.loopkit/memory.json + .loopkit/memory-first.txt).
"""
import json, os, subprocess, sys, tempfile

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory_first.py")
REG = {"graph": {"adapter": "codebase-memory", "fallback": "grep"},
       "memory": {"adapter": "mempalace", "palace": ".mempalace/palace", "notes_dir": "state/memory", "fallback": "files"}}


def project(memory_json=True, opt_in=True):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, ".loopkit"))
    if memory_json:
        json.dump(REG, open(os.path.join(d, ".loopkit", "memory.json"), "w"))
    if opt_in:
        open(os.path.join(d, ".loopkit", "memory-first.txt"), "w").write("# defaults\n")
    return d


PROJ = project()

# 2026-10-16: the Stop verifier's own listings. Names only, never content.
EXEMPT = [
    "git diff --name-only HEAD -- '*.js' '*.jsx' '*.ts' '*.tsx' '*.mjs' '*.cjs'",
    "git diff --name-only HEAD",
    "cd /x && git diff --name-only HEAD -- '*.ts'",
    "git diff --name-only HEAD -- '*.ts' ':!.claude/'",
    "git diff --name-only HEAD -- '*.ts' | grep -v '^.claude/'",
    "git diff --name-only HEAD | grep -vE '^(\\.claude|state|docs)/' | sort -u",
    "git diff --name-only HEAD; git ls-files --others --exclude-standard",
    "git diff --name-only HEAD && git ls-files --others --exclude-standard -- '*.ts'",
    "git diff --name-only HEAD 2>&1; echo \"---\"; git ls-files --others --exclude-standard | wc -l",
    "git diff HEAD --name-only -- '*.tsx'",
    "git status --porcelain",
    "git -C /repo diff --name-status HEAD -- 'app/x.ts'",
]

# Anything that can print code content stays gated.
GATED = [
    "git diff HEAD -- app/page.tsx",
    "git diff -p --name-only HEAD -- '*.ts'",
    "git diff --name-only HEAD --word-diff -- '*.ts'",
    "git status -v -- lib/x.ts",
    "git diff --name-only HEAD -- '*.ts' | grep -r foo",
    "git diff --name-only HEAD -- '*.ts' | grep -v x lib/a.ts",
    "git diff --name-only HEAD -- '*.ts' | xargs cat",
    "git diff --name-only HEAD -- '*.ts'; cat lib/a.ts",
    "git diff --name-only HEAD -- '*.ts' > out.txt",
    "git diff --name-only $(cat lib/a.ts)",
    "git diff --name-only HEAD -- '*.ts' --output=x.ts",
    "cd /x && sed -n 1,5p lib/a.ts",
    "git diff --name-only HEAD -- '*.ts' || cat lib/a.ts",
    "echo hi; grep -rn foo lib/",
]



def call(tool, tin, state, proj=None, sid="pin"):
    payload = {"session_id": sid, "tool_name": tool, "tool_input": tin}
    env = dict(os.environ, CLAUDE_CONFIG_DIR=state, CLAUDE_PROJECT_DIR=proj or PROJ)
    return subprocess.run([sys.executable, GATE], input=json.dumps(payload),
                          capture_output=True, text=True, env=env).returncode


def run(cmd, state, proj=None):
    return call("Bash", {"command": cmd}, state, proj)


GRAPH = ("mcp__codebase-memory-mcp__search_graph", {})
PALACE = ("mcp__mempalace__mempalace_search", {})


def main() -> int:
    bad = 0

    def check(want, got, label):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: {label}")

    for want, cases in ((0, EXEMPT), (2, GATED)):
        for cmd in cases:
            with tempfile.TemporaryDirectory() as state:
                check(want, run(cmd, state), cmd)
    for want, tool, tin, label in (
            (2, "Grep", {"pattern": "foo"}, "Grep tool"),
            (2, "Glob", {"pattern": "**/*.ts"}, "Glob tool"),
            (2, "Read", {"file_path": "/r/lib/a.ts"}, "Read of a code file"),
            (0, "Read", {"file_path": "/r/README.md"}, "Read of prose is not gated"),
            (0, "Bash", {"command": "ls -la"}, "plain shell is not gated")):
        with tempfile.TemporaryDirectory() as state:
            check(want, call(tool, tin, state), label)
    # Controls: both kinds unlock; one kind alone does not; another session does not.
    for label, steps, want in (("graph + memory unlock", [GRAPH, PALACE], 0),
                               ("graph alone does not unlock", [GRAPH], 2),
                               ("memory alone does not unlock", [PALACE], 2)):
        with tempfile.TemporaryDirectory() as state:
            for t, i in steps:
                call(t, i, state)
            check(want, run(GATED[0], state), "control: " + label)
    with tempfile.TemporaryDirectory() as state:
        call(*GRAPH, state, sid="other"); call(*PALACE, state, sid="other")
        check(2, run(GATED[0], state), "control: another session's queries do not unlock")
    with tempfile.TemporaryDirectory() as state:
        check(0, run(GATED[0], state, project(opt_in=False)), "control: passive without memory-first.txt")
        check(0, run(GATED[0], state, project(memory_json=False)), "control: passive without memory.json")
        p = subprocess.run([sys.executable, GATE], input="not json", capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_CONFIG_DIR=state, CLAUDE_PROJECT_DIR=PROJ))
        check(0, p.returncode, "control: fails open on bad input")
    print(f"{'PASS' if not bad else 'FAIL'}: {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
