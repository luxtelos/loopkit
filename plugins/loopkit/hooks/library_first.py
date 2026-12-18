#!/usr/bin/env python3
"""library_first.py — PreToolUse: look up the library's docs before writing app code.

Owner, 18 Dec 2026, after a masking feature was hand-built without checking
whether a maintained library already did the job: "why not research these
instead of re-inventing the wheel?" and "how can we make such hooks so that
you don't skip it? Rules should never be skipped." The project CLAUDE.md
already said "before deriving any implementation, query the library docs";
it was text, so it was skipped. This blocks.

Two gates:
 A. An Agent/Task dispatch of an IMPLEMENTER (subagent_type, or a prompt that
    says "you are the implementer") must carry a line
        Library check: <what was searched> → <result>
    with letters or digits on both sides of the arrow (U+2192).
 B. Writing app code (Edit/Write/MultiEdit/NotebookEdit, or a Bash command
    that writes: sed -i, perl -i, >, >>, tee, cp, mv, git apply, patch,
    open(..., 'w')) to a code file under one of the project's code dirs is
    blocked unless a docs lookup was made this session within the window.
    tests/, state/, docs/, specs/, .claude/, node_modules/ and non-code files
    are never gated. A Bash token holding `$` is not judged: it is a variable
    the hook cannot resolve (`$HOME/hooks/x.py` is not repo code).

Opt-in: passive until <project>/.loopkit/library-first.txt exists. Lines:
    code-dirs: app lib src components      (default: app lib src components
                                            hooks middleware integrations
                                            scripts db)
    docs-tool: <regex over MCP tool names>  (repeatable; adds to the default,
                                            Context7 query-docs / get-library-docs
                                            under any server name)
    window-hours: 4
An empty file turns it on with the defaults. Fails open on internal error.
"""
import json, os, re, sys, time
from pathlib import Path

DEFAULT_DIRS = ["app", "lib", "src", "components", "hooks", "middleware", "integrations", "scripts", "db"]
DEFAULT_DOCS = [r"__(query-docs|get-library-docs)$"]  # Context7 tool names, whatever the server id
CODE_EXT = r"\.(ts|tsx|js|jsx|mjs|cjs|py|sql|go|rb|java|kt|rs|cs)"
EXEMPT_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|state|docs|specs|\.claude|node_modules)/")
BASH_WRITE_RE = re.compile(
    r"(\bsed\s+(-[A-Za-z]*\s+)*-[A-Za-z]*i|\bperl\s+-[A-Za-z]*i|(^|[^0-9&>])>>?\s*[^\s&|]|\btee\b|"
    r"\bcp\s|\bmv\s|\bgit\s+apply\b|\bpatch\s|\bwrite_text\(|open\([^)]*['\"]w)")
LIB_LINE_RE = re.compile(r"^[ \t>*-]*Library check:[ \t]*(.+?)[ \t]*→[ \t]*(.+?)[ \t]*$", re.M)
ALNUM_RE = re.compile(r"[^\W_]", re.U)


def project_root(payload: dict) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd())


def load_config(root: Path):
    f = root / ".loopkit" / "library-first.txt"
    if not f.is_file():
        return None
    cfg = {"dirs": list(DEFAULT_DIRS), "docs": list(DEFAULT_DOCS), "window": 4 * 3600}
    for raw in f.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        if k == "code-dirs" and v:
            cfg["dirs"] = [re.escape(d.strip("/")) for d in v.split()]
        elif k == "docs-tool" and v:
            cfg["docs"].append(v)
        elif k == "window-hours":
            try:
                cfg["window"] = float(v) * 3600
            except ValueError:
                pass
    return cfg


def is_code_path(p: str, dirs) -> bool:
    if not p or "$" in p or EXEMPT_PATH_RE.search(p):
        return False
    return bool(re.search(r"(^|/)(" + "|".join(dirs) + r")/.*" + CODE_EXT + r"$", p))


def bash_writes_code(cmd: str, dirs) -> bool:
    if not BASH_WRITE_RE.search(cmd):
        return False
    # Judge each whole path token, never a fragment: "tests/lib/a.test.ts"
    # contains "lib/a.test.ts" but is a test file.
    return any(is_code_path(tok, dirs) for tok in re.split(r"[\s'\"=:|;&<>()]+", cmd))


def has_library_line(prompt: str) -> bool:
    return any(ALNUM_RE.search(m.group(1)) and ALNUM_RE.search(m.group(2))
               for m in LIB_LINE_RE.finditer(prompt or ""))


def state_file(sid: str) -> str:
    d = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude")), "state", "library-first")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, re.sub(r"[^A-Za-z0-9_.-]", "_", sid) + ".json")


def main() -> int:
    data = json.load(sys.stdin)
    cfg = load_config(project_root(data))
    if cfg is None:
        return 0
    sid = str(data.get("session_id") or "nosession")
    tool = str(data.get("tool_name") or "")
    tin = data.get("tool_input") or {}
    path = state_file(sid)
    try:
        marks = json.load(open(path))
    except Exception:
        marks = {}
    now = time.time()
    if any(re.search(rx, tool, re.I) for rx in cfg["docs"]):
        marks["docs"] = now
        json.dump(marks, open(path, "w"))
        return 0

    if tool in ("Agent", "Task"):
        st = str(tin.get("subagent_type") or "")
        prompt = str(tin.get("prompt") or "")
        if ("implementer" in st.lower() or re.search(r"\byou are the implementer\b", prompt, re.I)) \
                and not has_library_line(prompt):
            sys.stderr.write(
                "LIBRARY-FIRST GATE: an implementer brief must say whether a maintained library already does "
                "this job. Add one line\n"
                "  Library check: <libraries / docs ids / packages searched> → <result: use X | none fits because …>\n"
                "with real content on both sides of the arrow (U+2192). Research it first, then re-dispatch.\n")
            return 2
        return 0

    target = None
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        fp = str(tin.get("file_path") or tin.get("notebook_path") or "")
        if is_code_path(fp, cfg["dirs"]):
            target = fp
    elif tool == "Bash":
        if bash_writes_code(str(tin.get("command") or ""), cfg["dirs"]):
            target = "a code file via Bash"
    if not target or now - marks.get("docs", 0) <= cfg["window"]:
        return 0
    sys.stderr.write(
        "LIBRARY-FIRST GATE (.loopkit/library-first.txt; \"rules should never be skipped\"): writing app code ("
        + target + ") is blocked until a library-docs lookup (e.g. Context7 resolve-library-id then query-docs) "
        "was made in this session within the window. Query the docs of the library you are about to use or "
        "replace, for THIS change, cite what it said, then write the code.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
