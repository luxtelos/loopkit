#!/usr/bin/env python3
"""pr_body_sections_gate.py — PreToolUse: a PR body must carry the sections the project requires.

Owner rule (adopting project CLAUDE.md, 2026-07-09): "Every PR body carries a
`## Tickets` section ... A PR with no ticket reference is a process bug." It was
prose, so PRs went out without it. Owner, 18 Dec 2026: "Rules should never be
skipped." This reads the body of `gh pr create` / `gh pr edit --body…` and of the
GitHub MCP create/update_pull_request call, and refuses a body that misses a
required pattern.

Config, per project: `.loopkit/pr-body-sections.txt` (project = $CLAUDE_PROJECT_DIR,
else the payload cwd). One Python regex per line, each must `re.search` the body
(MULTILINE). Blank lines and `#` comments are ignored. An optional line
`repo: owner/name` scopes the file to that repository: a PR the command sends to
another repo (`--repo`/`-R`, or the MCP owner/repo) is not judged. No file =
passive.

A body the hook cannot see (built from `$(...)`, a variable, a file that does
not exist yet) is let through: this gate catches the forgotten section, not a
deliberate dodge. Fails open on an internal error.
"""
import json
import os
import re
import shlex
import sys

HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][\w-]*)\1")


def project_dir(data):
    return os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()


def load_config(pdir):
    path = os.path.join(pdir, ".loopkit", "pr-body-sections.txt")
    if not os.path.isfile(path):
        return None, []
    repo, pats = None, []
    for line in open(path, encoding="utf-8"):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.lower().startswith("repo:"):
            repo = s.split(":", 1)[1].strip().lower()
            continue
        try:
            pats.append((s, re.compile(s, re.M)))
        except re.error:
            continue
    return repo, pats


def split_heredocs(cmd):
    """Return (command without heredoc bodies, [bodies in order])."""
    lines = cmd.split("\n")
    out, bodies, i = [], [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        delims = [m.group(2) for m in HEREDOC_RE.finditer(line)]
        i += 1
        for d in delims:
            body = []
            while i < len(lines) and lines[i].strip() != d:
                body.append(lines[i])
                i += 1
            i += 1
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


def tokens(text):
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return text.split()


def gh_pr_calls(cmd, cwd):
    """Yield (subcommand, body or None if unknown/absent, body_given, repo) per gh pr create/edit."""
    flat, bodies = split_heredocs(cmd)
    toks = tokens(flat)
    seps = {";", "&&", "||", "|", "&", "(", ")"}
    segs, cur = [], []
    for t in toks:
        if t in seps:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    hd = iter(bodies)
    for seg in segs:
        # heredoc bodies are consumed in order, one per segment that opens one
        seg_heredoc = next(hd, None) if any(t.startswith("<<") for t in seg) else None
        i = 0
        while i < len(seg) and re.match(r"^[A-Za-z_]\w*=", seg[i]):
            i += 1
        rest = seg[i:]
        if len(rest) >= 3 and os.path.basename(rest[0]) == "gh" and rest[1] == "pr" and rest[2] in ("create", "edit"):
            sub, args = rest[2], rest[3:]
            body, given, repo = None, False, None
            j = 0
            while j < len(args):
                a = args[j]
                nxt = args[j + 1] if j + 1 < len(args) else None
                if a in ("--body", "-b") and nxt is not None:
                    body, given = nxt, True
                    j += 2
                    continue
                if a.startswith("--body="):
                    body, given = a.split("=", 1)[1], True
                elif a in ("--body-file", "-F") and nxt is not None:
                    given = True
                    if nxt == "-":
                        body = seg_heredoc
                    else:
                        p = nxt if os.path.isabs(nxt) else os.path.join(cwd, nxt)
                        body = open(p, encoding="utf-8").read() if os.path.isfile(p) else None
                    j += 2
                    continue
                elif a in ("--repo", "-R") and nxt is not None:
                    repo = nxt.lower()
                    j += 2
                    continue
                elif a.startswith("--repo="):
                    repo = a.split("=", 1)[1].lower()
                elif a in ("--fill", "--fill-first", "--fill-verbose", "-f") and sub == "create":
                    if not given:
                        body, given = "", True
                j += 1
            if body is not None and re.search(r"\$\(|\$\{|\$[A-Za-z_]|`", body):
                body = None  # built at run time: not visible here
            if sub == "create" and not given:
                body, given = "", True  # gh would prompt or send an empty body
            yield sub, body, given, repo


def repo_matches(scope, repo):
    if not scope or not repo:
        return True
    repo = repo.lower().rstrip("/")
    repo = re.sub(r"^https?://github\.com/", "", repo)
    repo = re.sub(r"\.git$", "", repo)
    return repo == scope


def missing(pats, body):
    return [src for src, rx in pats if not rx.search(body or "")]


def main():
    data = json.load(sys.stdin)
    tool = str(data.get("tool_name") or "")
    tin = data.get("tool_input") or {}
    scope, pats = load_config(project_dir(data))
    if not pats:
        return 0
    problems = []
    if tool == "Bash":
        cwd = data.get("cwd") or project_dir(data)
        for sub, body, given, repo in gh_pr_calls(str(tin.get("command") or ""), cwd):
            if not given or body is None or not repo_matches(scope, repo):
                continue
            m = missing(pats, body)
            if m:
                problems.append((f"gh pr {sub}", m))
    elif re.search(r"(create|update)_pull_request$", tool):
        if "body" not in tin and tool.endswith("update_pull_request"):
            return 0
        owner, name = tin.get("owner"), tin.get("repo")
        repo = f"{owner}/{name}" if owner and name else None
        if repo_matches(scope, repo):
            m = missing(pats, str(tin.get("body") or ""))
            if m:
                problems.append((tool, m))
    if not problems:
        return 0
    sys.stderr.write(
        "PR-BODY GATE (project rule in .loopkit/pr-body-sections.txt; project CLAUDE.md: \"Every PR body carries a "
        "`## Tickets` section ... A PR with no ticket reference is a process bug\"): the body is missing:\n")
    for where, m in problems:
        for src in m:
            sys.stderr.write(f"  [{where}] /{src}/\n")
    sys.stderr.write("Add the section (for example: `## Tickets` with `Fixes #N` for each bug and `Part of #N` for the "
                     "feature/epic), then run it again.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
