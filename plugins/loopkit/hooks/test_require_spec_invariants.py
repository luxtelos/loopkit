#!/usr/bin/env python3
"""Cases for require_spec_invariants.py — a NEW spec carries its invariant catalog.

usage: python3 hooks/test_require_spec_invariants.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOK = str(Path(__file__).with_name("require_spec_invariants.py"))

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"  (got {got!r}, want {want!r})"))
    if not ok:
        fails += 1


def world(opt_in=False, opt_in_lines="# on\n", disabled=()):
    td = tempfile.mkdtemp(prefix="require_spec_invariants-")
    root = Path(td) / "proj"
    (root / ".loopkit").mkdir(parents=True)
    (root / "specs").mkdir()
    if opt_in:
        (root / ".loopkit" / "spec-sections.txt").write_text(opt_in_lines)
    if disabled:
        (root / ".loopkit" / "block-disabled.txt").write_text("\n".join(disabled) + "\n")
    return {"td": td, "root": root}


def run(w, tool, file_path, content="", raw_stdin=None):
    payload = raw_stdin if raw_stdin is not None else json.dumps({
        "tool_name": tool,
        "tool_input": {"file_path": file_path, "content": content},
    })
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(w["root"])
    p = subprocess.run([sys.executable, HOOK], input=payload,
                       capture_output=True, text=True, env=env)
    return p.returncode, p.stderr


GOOD = "# Spec\n\n## Invariants\n\n| ID | statement | kind | enforced by | verified by |\n"
OPTOUT = "# Spec\n\nInvariants: none — pure process note, no state to keep true.\n"
BARE = "# Spec\n\n## Outcome\n\nSomething.\n"


w = world(opt_in=True)
spec = str(w["root"] / "specs" / "new-thing.md")

print("gate active (opt-in file present):")
rc, err = run(w, "Write", spec, BARE)
check("new spec without catalog is blocked", rc, 2)
check("block message names the file", spec in err, True)
check("block message names the kill switch", "spec-invariants" in err, True)
rc, _ = run(w, "Write", spec, GOOD)
check("new spec with ## Invariants passes", rc, 0)
rc, _ = run(w, "Write", spec, "# S\n\n### Invariants (catalog)\nrows\n")
check("deeper heading level passes", rc, 0)
rc, _ = run(w, "Write", spec, OPTOUT)
check("explicit opt-out line with a reason passes", rc, 0)
rc, _ = run(w, "Write", spec, "# S\n\nInvariants: none —\n")
check("opt-out without a reason is blocked", rc, 2)
rc, _ = run(w, "Write", spec, "# S\n\nthe non-invariants of this\n")
check("'non-invariants' prose satisfies nothing", rc, 2)
rc, _ = run(w, "Write", spec, "# S\n\nInvariants: none -- legacy double hyphen, why given\n")
check("double-hyphen opt-out passes", rc, 0)

print("amendments and non-targets:")
existing = w["root"] / "specs" / "already-there.md"
existing.write_text(BARE)
rc, _ = run(w, "Edit", str(existing), BARE)
check("Edit to an existing spec passes", rc, 0)
rc, _ = run(w, "Write", str(existing), BARE)
check("Write over an existing spec passes (overwrite is governance's case)", rc, 0)
rc, _ = run(w, "Edit", spec, BARE)
check("Edit naming a nonexistent spec passes (tool itself fails it)", rc, 0)
rc, _ = run(w, "Write", str(w["root"] / "docs" / "note.md"), BARE)
check("file outside specs/ passes", rc, 0)
rc, _ = run(w, "Write", str(w["root"] / "specs" / "data.json"), "{}")
check("non-md file under specs/ passes", rc, 0)
rc, _ = run(w, "Write", str(w["root"] / "specs" / "sub" / "deep.md"), BARE)
check("nested path under specs/ is not matched (flat specs/ contract)", rc, 0)
rc, _ = run(w, "Bash", spec, BARE)
check("non-edit tool passes (Bash writes are protect_governance's door)", rc, 0)

print("path normalization (the review finding on this hook's first version):")
rc, _ = run(w, "Write", str(w["root"] / "specs" / "." / "evil.md"), BARE)
check("specs/./x.md is still a new spec — blocked", rc, 2)
rc, _ = run(w, "Write", str(w["root"] / "specs") + "//evil2.md", BARE)
check("specs//x.md is still a new spec — blocked", rc, 2)
rc, _ = run(w, "Write", str(w["root"] / "specs" / ".." / "specs" / "evil3.md"), BARE)
check("specs/../specs/x.md normalizes back into specs/ — blocked", rc, 2)
rc, _ = run(w, "Write", str(w["root"] / "specs" / ".." / "docs" / "note2.md"), BARE)
check("specs/../docs/x.md normalizes OUT of specs/ — passes", rc, 0)

print("passivity and switches:")
w2 = world(opt_in=False)
rc, _ = run(w2, "Write", str(w2["root"] / "specs" / "x.md"), BARE)
check("passive without .loopkit/spec-sections.txt", rc, 0)
w3 = world(opt_in=True, disabled=("spec-invariants",))
rc, _ = run(w3, "Write", str(w3["root"] / "specs" / "x.md"), BARE)
check("kill switch disables the gate", rc, 0)

print("extra required sections from the opt-in file:")
w4 = world(opt_in=True, opt_in_lines="# extra\n(?im)^##\\s*Rollback\\b\n")
s4 = str(w4["root"] / "specs" / "y.md")
rc, err = run(w4, "Write", s4, GOOD)
check("catalog present but extra section missing is blocked", rc, 2)
check("message quotes the missing extra pattern", "Rollback" in err, True)
rc, _ = run(w4, "Write", s4, GOOD + "\n## Rollback\n\nsteps\n")
check("catalog + extra section passes", rc, 0)
w5 = world(opt_in=True, opt_in_lines="(?im^broken[\n")
rc, _ = run(w5, "Write", str(w5["root"] / "specs" / "z.md"), GOOD)
check("a bad regex in config never blocks", rc, 0)

print("malformed input is an allow:")
rc, _ = run(w, "Write", spec, raw_stdin="not json")
check("non-JSON stdin passes", rc, 0)
rc, _ = run(w, "Write", spec, raw_stdin=json.dumps(["list"]))
check("non-dict payload passes", rc, 0)
rc, _ = run(w, "Write", spec, raw_stdin=json.dumps({"tool_name": "Write", "tool_input": "str"}))
check("non-dict tool_input passes", rc, 0)

sys.exit(1 if fails else 0)
