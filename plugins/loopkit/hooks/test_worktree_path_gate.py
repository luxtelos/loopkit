#!/usr/bin/env python3
"""Pins for worktree_path_gate.py. Run: python3 test_worktree_path_gate.py
Builds a real superproject + submodule-shaped repo (gitdir under .git/modules, core.worktree set),
the exact layout of the trap. 0 = allowed, 2 = blocked."""
import json, os, subprocess, sys, tempfile

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worktree_path_gate.py")


def sh(*a, cwd=None):
    subprocess.run(list(a), cwd=cwd, check=True, capture_output=True)


def submodule_shaped(root):
    """root/super/.git/modules/sub is the gitdir; root/super/ext/sub is the checkout (its .git is a file)."""
    sup = os.path.join(root, "super")
    gitdir = os.path.join(sup, ".git", "modules", "sub")
    co = os.path.join(sup, "ext", "sub")
    os.makedirs(co)
    os.makedirs(os.path.dirname(gitdir))
    sh("git", "init", "-q", "--separate-git-dir", gitdir, co)
    sh("git", "--git-dir", gitdir, "config", "core.worktree", os.path.relpath(co, gitdir))
    return co, gitdir


def run(cmd, cwd, proj, cfg=None):
    if cfg is not None:
        os.makedirs(os.path.join(proj, ".loopkit"), exist_ok=True)
        open(os.path.join(proj, ".loopkit", "worktree-root"), "w").write(cfg)
    p = subprocess.run([sys.executable, GATE], input=json.dumps({"session_id": "pin", "cwd": cwd, "tool_name": "Bash", "tool_input": {"command": cmd}}),
                       capture_output=True, text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=proj))
    return p.returncode, p.stderr


def main():
    bad = 0
    with tempfile.TemporaryDirectory() as root:
        root = os.path.realpath(root)
        co, gitdir = submodule_shaped(root)
        wt = os.path.join(co, ".claude", "worktrees")
        cases = [
            (2, "git worktree add .claude/worktrees/x -b fix/x", None, "relative path (the submodule trap)"),
            (2, "git worktree add ../x", None, "relative path, no config"),
            (2, f"git -C {co} worktree add -b fix/x .claude/worktrees/x dev", ".claude/worktrees", "relative after -b"),
            (2, f"git worktree add {gitdir}/.claude/worktrees/x", ".claude/worktrees", "absolute but inside the gitdir"),
            (2, f"git worktree add /tmp/x", ".claude/worktrees", "absolute but outside the root"),
            (0, f"git worktree add {wt}/fix-x -b fix/x github/dev", ".claude/worktrees", "control: absolute under the real root"),
            (0, f"git worktree add -b fix/x {wt}/fix-x", ".claude/worktrees", "control: -b first"),
            (0, f"git worktree add /tmp/anywhere", None, "control: absolute and no config"),
            (0, f"git worktree add {wt}/a", wt, "control: absolute config value"),
            (0, "git worktree list --porcelain", ".claude/worktrees", "control: list"),
            (0, f"git worktree remove {wt}/a", ".claude/worktrees", "control: remove"),
        ]
        for want, cmd, cfg, label in cases:
            with tempfile.TemporaryDirectory() as proj:
                got, err = run(cmd, co, proj, cfg)
            ok = got == want; bad += not ok
            print(("ok  " if ok else "FAIL"), f"want={want} got={got} :: {label}" + ("" if ok else f" :: {err.strip()[:200]}"))
    p = subprocess.run([sys.executable, GATE], input="nope", capture_output=True, text=True)
    ok = p.returncode == 0; bad += not ok
    print(("ok  " if ok else "FAIL"), f"want=0 got={p.returncode} :: fails open")
    print(f"{'PASS' if not bad else 'FAIL'}: {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
