#!/usr/bin/env python3
"""worktree_path_gate.py — PreToolUse: `git worktree add` takes an ABSOLUTE path, under the project's worktree root.

Owner rule (adopting project CLAUDE.md, 2026-09-07): worktrees go under the
project's `.claude/worktrees/<slug>`, named with an ABSOLUTE path. When the
project is a git SUBMODULE its `.git` is a file (`gitdir: ../../.git/modules/x`),
so a `git worktree add` given a relative path resolves against that gitdir and
the worktree lands under `<superproject>/.git/modules/x/.claude/worktrees/…`.
It was prose, and on 18 Dec 2026 that folder still held stray agent worktrees.
Owner, 18 Dec 2026: "Rules should never be skipped."

Blocks `git worktree add` when
  1. the new path is relative (any repo: a relative path depends on where git
     thinks it is, which is exactly the submodule trap), or
  2. the project sets `.loopkit/worktree-root` and the path is not inside it.
     The file holds one path; a relative one is read against the repository's
     REAL working tree, found through `core.worktree` of the common git dir
     (`git worktree list` names the gitdir itself for a submodule, which is the
     very trap). `~` is expanded.
Fails open on an internal error.
"""
import json
import os
import re
import shlex
import subprocess
import sys

OPTS_WITH_ARG = {"-b", "-B", "--reason", "--orphan"}


def project_dir(data):
    return os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()


def git(cwd, *args):
    try:
        p = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=3)
        return p.stdout.strip()
    except Exception:
        return ""


def real_root(cwd):
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common:
        try:
            wt = subprocess.run(["git", "--git-dir", common, "config", "--get", "core.worktree"],
                                capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception:
            wt = ""
        if wt:
            return os.path.normpath(os.path.join(common, wt))
        if os.path.basename(common) == ".git":
            return os.path.dirname(common)
    return git(cwd, "rev-parse", "--show-toplevel") or cwd


def tokens(text):
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return text.split()


def adds(cmd, cwd):
    """Yield (dir the git command runs in, new worktree path token)."""
    seps = {";", "&&", "||", "|", "&", "(", ")"}
    segs, cur = [], []
    for t in tokens(cmd):
        if t in seps:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    here = cwd
    for seg in segs:
        if seg[0] == "cd" and len(seg) > 1:
            here = os.path.join(here, os.path.expanduser(seg[1]))
            continue
        i = 0
        while i < len(seg) and re.match(r"^[A-Za-z_]\w*=", seg[i]):
            i += 1
        s = seg[i:]
        if not s or os.path.basename(s[0]) != "git":
            continue
        j, d = 1, here
        while j < len(s) and s[j].startswith("-"):
            if s[j] in ("-C", "-c") and j + 1 < len(s):
                if s[j] == "-C":
                    d = os.path.join(here, os.path.expanduser(s[j + 1]))
                j += 2
            else:
                j += 1
        if s[j:j + 2] != ["worktree", "add"]:
            continue
        args, k = s[j + 2:], 0
        while k < len(args):
            a = args[k]
            if a in OPTS_WITH_ARG:
                k += 2
                continue
            if a.startswith("-"):
                k += 1
                continue
            yield d, a
            break


def main():
    data = json.load(sys.stdin)
    if data.get("tool_name") != "Bash":
        return 0
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    if "worktree" not in cmd:
        return 0
    cwd = data.get("cwd") or project_dir(data)
    cfg_path = os.path.join(project_dir(data), ".loopkit", "worktree-root")
    cfg = open(cfg_path).read().strip() if os.path.isfile(cfg_path) else ""
    for d, path in adds(cmd, cwd):
        p = os.path.expanduser(path)
        if not os.path.isabs(p):
            sys.stderr.write(
                f"WORKTREE GATE (CLAUDE.md, owner 2026-09-07: \"named with an ABSOLUTE path\"): `git worktree add {path}` is relative. "
                "In a submodule a relative path resolves against the gitdir (.git/modules/…), not the checkout. "
                "Give the absolute path" + (f" under {cfg}" if cfg else "") + ".\n")
            return 2
        if cfg:
            c = os.path.expanduser(cfg)
            root = c if os.path.isabs(c) else os.path.join(real_root(d), c)
            root = os.path.normpath(root)
            if not (os.path.normpath(p) + os.sep).startswith(root + os.sep):
                sys.stderr.write(
                    f"WORKTREE GATE (.loopkit/worktree-root; CLAUDE.md: \"Worktrees go under <mvp>/.claude/worktrees/<slug>\"): "
                    f"{p} is outside {root}. Use {root}/<slug>.\n")
                return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
