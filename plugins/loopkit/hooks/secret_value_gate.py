#!/usr/bin/env python3
"""secret_value_gate.py — PreToolUse: no credential VALUE goes into a file, a command, a PR, or a message.

Owner rule (adopting project CLAUDE.md, 2026-07-27): "Never write a credential value
into any tracked file — not CLAUDE.md, not a spec, not a runbook, not a PR
body, not a Slack message ... Read them from the environment; never echo, never
log, never persist them." And: "Any token that reaches a chat window ... is
burned." It was prose; on 2026-11-24 two whsec_ values were burned in chat and
on 2026-12-10 a key was printed. Owner, 18 Dec 2026: "Rules should never be
skipped."

Blocks two shapes:
  A. A high-confidence credential value in what a tool is about to write or
     send: Write/Edit/MultiEdit/NotebookEdit content, a Bash command, or any
     string an MCP tool is given (PR bodies, Slack text, issue comments).
     Shapes: GitHub (ghp_/gho_/ghu_/ghs_/ghr_, github_pat_), Stripe live keys and
     webhook secrets (sk_live_/rk_live_/whsec_), Slack (xox?-), AWS (AKIA…),
     Anthropic (sk-ant-), OpenAI-style (sk-proj-), and PEM private-key blocks.
     Test-mode keys (sk_test_) are not in the list.
  B. A Bash command that prints a secret-named variable to the output:
     `echo $X` / `printf … $X` / `printenv X` where X ends in or contains
     PAT, TOKEN, SECRET, PASSWORD, API_KEY, PRIVATE_KEY, MANAGEMENT_KEY.
     A length (`${#X}`), a presence test (`${X:+set}`), and git's
     `credential.helper` (the sanctioned way to hand a PAT to git) are allowed.
A test that needs a token-shaped string builds it at run time
("ghp_" + "x" * 36). Fails open on an internal error.
"""
import json
import re
import shlex
import sys

VALUE_RES = [
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{60,}\b")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}\b")),
    ("Stripe webhook secret", re.compile(r"\bwhsec_[A-Za-z0-9+/=]{24,}\b")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    ("AWS access key id", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI project key", re.compile(r"\bsk-proj-[A-Za-z0-9_-]{20,}")),
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----")),
]
SECRET_NAME = r"[A-Za-z_]*(?:PAT|TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|APIKEY|PRIVATE_KEY|MANAGEMENT_KEY|ACCESS_KEY)[A-Za-z0-9_]*"
VAR_USE_RE = re.compile(r"\$(?:\{(" + SECRET_NAME + r")(?:\}|[^:#}])|(" + SECRET_NAME + r")\b)")


def strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from strings(x)


def find_values(texts):
    hits = []
    for t in texts:
        for label, rx in VALUE_RES:
            if rx.search(t):
                hits.append(label)
    return sorted(set(hits))


def tokens(text):
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return text.split()


def prints_secret(cmd):
    if "credential.helper" in cmd:
        return None
    seps = {";", "&&", "||", "|", "&", "(", ")"}
    cur, segs = [], []
    for t in tokens(cmd):
        if t in seps:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    for seg in segs:
        i = 0
        while i < len(seg) and re.match(r"^[A-Za-z_]\w*=", seg[i]):
            i += 1
        s = seg[i:]
        if not s:
            continue
        if s[0] in ("echo", "printf"):
            for a in s[1:]:
                m = VAR_USE_RE.search(a)
                if m:
                    return m.group(1) or m.group(2)
        if s[0] == "printenv":
            for a in s[1:]:
                if re.fullmatch(SECRET_NAME, a):
                    return a
    return None


def main():
    data = json.load(sys.stdin)
    tool = str(data.get("tool_name") or "")
    tin = data.get("tool_input") or {}
    if tool in ("Read", "Grep", "Glob"):
        return 0
    if tool in ("Write",):
        texts = [str(tin.get("content") or "")]
    elif tool == "Edit":
        texts = [str(tin.get("new_string") or "")]
    elif tool == "MultiEdit":
        texts = [str(e.get("new_string") or "") for e in (tin.get("edits") or [])]
    elif tool == "NotebookEdit":
        texts = [str(tin.get("new_source") or "")]
    else:
        texts = list(strings(tin))
    hits = find_values(texts)
    printed = prints_secret(str(tin.get("command") or "")) if tool == "Bash" else None
    if not hits and not printed:
        return 0
    msg = "SECRET GATE (CLAUDE.md: \"Never write a credential value into any tracked file ... never echo, never log, never persist them\"; " \
          "a token that reaches a chat window is burned): "
    if hits:
        msg += f"this {tool} call carries what looks like a real {', '.join(hits)}. Name the VARIABLE and where it is set; never the value. " \
               "A test that needs a token-shaped string builds it at run time (\"ghp_\" + \"x\" * 36). If a real value was pasted anywhere, " \
               "treat it as burned: revoke and reissue. "
    if printed:
        msg += f"the command prints ${printed} to the output. Test presence with `[ -n \"${printed}\" ]` or a length with `${{#{printed}}}`; " \
               "pass it to the program that needs it without echoing it. "
    sys.stderr.write(msg.rstrip() + "\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
