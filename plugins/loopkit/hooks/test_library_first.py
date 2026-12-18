#!/usr/bin/env python3
"""Pins for library_first.py. Run: python3 test_library_first.py
Each case runs in a fresh state dir (no Context7 query recorded): exit 0 = allowed, 2 = gated.
"""
import json, os, subprocess, sys, tempfile

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library_first.py")
ARROW = "→"
GOOD = f"Library check: libfoo, libbar (Context7 + npm) {ARROW} none fits; keep mask.js"


PROJ = tempfile.mkdtemp()   # opted-in project: .loopkit/library-first.txt exists
os.makedirs(os.path.join(PROJ, ".loopkit"))
open(os.path.join(PROJ, ".loopkit", "library-first.txt"), "w").write("# defaults\n")
BARE = tempfile.mkdtemp()   # project without the file: gate is passive


def run(tool, tin, state, sid="pin", proj=None):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=state, CLAUDE_PROJECT_DIR=proj or PROJ)
    p = subprocess.run([sys.executable, GATE], input=json.dumps({"session_id": sid, "tool_name": tool, "tool_input": tin}),
                       capture_output=True, text=True, env=env)
    return p.returncode


CASES = [
    # (want, tool, tool_input, label)
    (2, "Agent", {"subagent_type": "loopkit:implementer", "prompt": "fix mask.js"}, "implementer brief without the line"),
    (2, "Agent", {"subagent_type": "general-purpose", "prompt": "You are the implementer for ONE PR"}, "implementer named in prompt"),
    (2, "Agent", {"subagent_type": "loopkit:implementer", "prompt": f"Library check: {ARROW} none"}, "empty left side"),
    (2, "Agent", {"subagent_type": "loopkit:implementer", "prompt": "Library check: x -> y"}, "ASCII arrow"),
    (2, "Agent", {"subagent_type": "loopkit:implementer", "prompt": f"Library check: !!! {ARROW} ???"}, "no letters either side"),
    (0, "Agent", {"subagent_type": "loopkit:implementer", "prompt": "brief\n" + GOOD + "\nmore"}, "implementer with a real line"),
    (0, "Agent", {"subagent_type": "loopkit:reviewer", "prompt": "review it"}, "reviewer is not gated"),
    (0, "Agent", {"subagent_type": "general-purpose", "prompt": "research redaction libraries"}, "research agent not gated"),
    (2, "Edit", {"file_path": "/repo/lib/services/x/mask.js"}, "edit lib code"),
    (2, "Write", {"file_path": "/repo/app/api/x/route.ts"}, "write app code"),
    (2, "Write", {"file_path": "/repo/scripts/db_seeders/seed.js"}, "write scripts code"),
    (0, "Edit", {"file_path": "/repo/tests/lib/x.test.ts"}, "tests not gated"),
    (0, "Edit", {"file_path": "/repo/state/triage.md"}, "state not gated"),
    (0, "Write", {"file_path": "/repo/lib/services/x/VENDORED.json"}, "json not gated"),
    (0, "Edit", {"file_path": "/repo/.claude/hooks/x.py"}, ".claude not gated"),
    (2, "Bash", {"command": "sed -i '' 's/a/b/' lib/services/x.ts"}, "bash sed -i on lib"),
    (2, "Bash", {"command": "cat > app/page.tsx <<'EOF'\nx\nEOF"}, "bash heredoc into app"),
    (2, "Bash", {"command": "echo x >> components/a.tsx"}, "bash append to components"),
    (2, "Bash", {"command": "cp /tmp/a.ts lib/b.ts"}, "bash cp into lib"),
    (0, "Bash", {"command": "cat lib/services/x.ts"}, "bash read is not a write"),
    (0, "Bash", {"command": "grep -n foo lib/a.ts 2>/dev/null"}, "stderr redirect is not a write"),
    (0, "Bash", {"command": "sed -i '' 's/a/b/' tests/lib/a.test.ts"}, "bash write to tests"),
    (0, "Bash", {"command": "npm run test:agent -- tests/lib/a.test.ts > /tmp/out.txt"}, "redirect to a non-code file"),
    (0, "Bash", {"command": "python3 - <<'X'\nopen(p,'w')\nX\npython3 \"$CLAUDE_CONFIG_DIR/hooks/test_x.py\""}, "a $VAR path is not repo code (18 Dec false positive)"),
    (2, "Write", {"file_path": "/repo/src/main.go"}, "src/ go file is gated by default"),
]


def main() -> int:
    bad = 0
    for want, tool, tin, label in CASES:
        with tempfile.TemporaryDirectory() as st:
            got = run(tool, tin, st)
        ok = got == want
        bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: {label}")
    # Controls: a Context7 query-docs call unlocks code writes; resolve alone does not; another session does not.
    for qtool, want, label in (("mcp__context7__query-docs", 0, "context7 query-docs unlocks"),
                               ("mcp__6ae3ed7e-bd9f-4072-8658-c11ec14df9d5__query-docs", 0, "claude.ai Context7 connector unlocks"),
                               ("mcp__context7__resolve-library-id", 2, "resolve alone does not unlock")):
        with tempfile.TemporaryDirectory() as st:
            run(qtool, {}, st)
            got = run("Edit", {"file_path": "/repo/lib/a.ts"}, st)
        ok = got == want; bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: control: {label}")
    with tempfile.TemporaryDirectory() as st:
        run("mcp__context7__query-docs", {}, st, sid="other")
        got = run("Edit", {"file_path": "/repo/lib/a.ts"}, st, sid="pin")
    ok = got == 2; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=2 got={got} :: control: another session's lookup does not unlock")
    with tempfile.TemporaryDirectory() as st:
        got = run("Edit", {"file_path": "/repo/lib/a.ts"}, st, proj=BARE)
    ok = got == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={got} :: control: passive without .loopkit/library-first.txt")
    cust = tempfile.mkdtemp(); os.makedirs(os.path.join(cust, ".loopkit"))
    open(os.path.join(cust, ".loopkit", "library-first.txt"), "w").write("code-dirs: pkg\ndocs-tool: ^mcp__mydocs__lookup$\n")
    for label, steps, want in (("custom code-dirs: lib/ no longer gated", [("Edit", {"file_path": "/r/lib/a.ts"})], 0),
                               ("custom code-dirs: pkg/ gated", [("Edit", {"file_path": "/r/pkg/a.ts"})], 2),
                               ("custom docs-tool unlocks", [("mcp__mydocs__lookup", {}), ("Edit", {"file_path": "/r/pkg/a.ts"})], 0)):
        with tempfile.TemporaryDirectory() as st:
            for t, i in steps:
                got = run(t, i, st, proj=cust)
        ok = got == want; bad += not ok
        print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: control: {label}")
    with tempfile.TemporaryDirectory() as st:
        p = subprocess.run([sys.executable, GATE], input="not json", capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_CONFIG_DIR=st, CLAUDE_PROJECT_DIR=PROJ))
    ok = p.returncode == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={p.returncode} :: control: fails open on bad input")
    print(f"{'PASS' if not bad else 'FAIL'}: {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
