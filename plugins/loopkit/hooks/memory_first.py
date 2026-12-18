#!/usr/bin/env python3
"""memory_first.py — PreToolUse: consult memory before reading or searching code.

Owner rule 2026-10-06: "what would it take to first refer to codebase memory
mcp and mempalace and memory first before digging". A reminder never blocks,
and every new spelling of a search (git grep, git show | grep, sed on a file,
cat, head, Read) walked past a blocklist. So this is an ALLOWLIST gate: ANY
touch of code content is blocked until, in this session and within the window,
every configured recall adapter was queried — the graph (`graph` in
.loopkit/memory.json) and the episodic memory (`memory`). Which tool counts is
the adapter module's own RECALL_* patterns; the hook never names a server.

Code = a Grep/Glob call, a Read of a code file, or a Bash command that searches
(git grep, grep -r, rg, ag) or names a code file / code directory. Exempt: a
Bash line that only LISTS file names (`git diff --name-only …`, `git ls-files`,
`git status --short`), optionally piped into stdin-only filters — the Stop
verifier must be able to list changed files before anything else.

Opt-in: passive until BOTH .loopkit/memory.json (the registry) and
.loopkit/memory-first.txt exist. memory-first.txt lines:
    code-dirs: app lib src components hooks middleware scripts tests db
    window-minutes: 45
Fails open on any internal error (a broken gate must not brick the session).
"""
import json, os, re, sys, time
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT))

DEFAULT_DIRS = ["app", "lib", "src", "components", "hooks", "middleware", "scripts", "tests", "db"]
CODE_EXT = r"\.(ts|tsx|js|jsx|mjs|cjs|sql|py|go|rb|java|kt|rs|cs|fizz|qnt|tla)\b"
SEARCH_RE = re.compile(r"(\bgit\s+(-C\s+\S+\s+)?grep\b|\bgrep\s+-[A-Za-z]*[rR]|\brg\s|\bag\s)")
GIT_LISTING_RE = re.compile(
    r"^git\s+(-C\s+\S+\s+)?"
    r"(diff\b(?=[^<>`$]*\s--name-(only|status)\b)|ls-files\b|status\b)"
    r"[^<>`$]*$")
CONTENT_FLAG_RE = re.compile(
    r"\s(-p|-u|-U\d*|-v+|--patch\S*|--unified\S*|--word-diff\S*|--color-words\S*"
    r"|--verbose|--output\S*|--ext-diff|--textconv)(?=\s|$)")
FILTER_RE = re.compile(
    r"^(grep(\s+-[vEiFxwnc]+)*\s+('[^']*'|\"[^\"$`]*\"|[^\s'\"$`]+)"
    r"|sort(\s+-[urn]+)*|uniq(\s+-c)?|wc\s+-l|awk\s+'NF'"
    r"|head(\s+-n\s*\d+|\s+-\d+)?|tail(\s+-n\s*\d+|\s+-\d+)?)$")
CD_RE = re.compile(r"^cd\s+[^\s$`]+$")
ECHO_RE = re.compile(r"^echo(\s+('[^']*'|\"[^\"$`]*\"|[^\s'\"$`;|&<>]+))*$")


def is_name_only_listing(cmd: str) -> bool:
    """True when every part of `cmd` only lists or filters file NAMES."""
    plain = re.sub(r"\s+2>(&1|/dev/null)(?=\s|$)", "", cmd).strip()
    if not plain or re.search(r"[<>`$]", plain):
        return False
    listed = False
    for part in re.split(r"\s*(?:&&|;)\s*", plain):
        part = part.strip()
        if not part:
            continue
        if CD_RE.match(part) or ECHO_RE.match(part):
            continue
        stages = [s.strip() for s in part.split("|")]
        if "" in stages or "||" in part:
            return False
        head, filters = stages[0], stages[1:]
        if not GIT_LISTING_RE.match(head) or CONTENT_FLAG_RE.search(head):
            return False
        if not all(FILTER_RE.match(f) for f in filters):
            return False
        listed = True
    return listed


def project_root(payload: dict) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd())


def load_config(root: Path):
    f = root / ".loopkit" / "memory-first.txt"
    if not f.is_file() or not (root / ".loopkit" / "memory.json").is_file():
        return None
    cfg = {"dirs": list(DEFAULT_DIRS), "window": 45 * 60}
    for raw in f.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        if k == "code-dirs" and v:
            cfg["dirs"] = [re.escape(d.strip("/")) for d in v.split()]
        elif k == "window-minutes":
            try:
                cfg["window"] = float(v) * 60
            except ValueError:
                pass
    return cfg


def recall_patterns(root: Path) -> dict:
    """{kind: (mcp_rx, bash_rx)} for the graph and memory kinds memory.json names.

    Read from the adapter modules' own RECALL_* patterns, statically: building
    the registry probes each CLI's availability, far too slow for a hook that
    runs before every Read and Grep."""
    cfg = json.loads((root / ".loopkit" / "memory.json").read_text(encoding="utf-8"))
    from loopkit_memory import graph, palace
    mods = {"graph": graph, "memory": palace}
    return {k: (mods[k].RECALL_MCP, mods[k].RECALL_BASH)
            for k in ("graph", "memory") if isinstance(cfg.get(k), dict)}


def state_file(sid: str) -> str:
    d = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude")), "state", "memory-first")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, re.sub(r"[^A-Za-z0-9_.-]", "_", sid) + ".json")


def main() -> int:
    data = json.load(sys.stdin)
    root = project_root(data)
    cfg = load_config(root)
    if cfg is None:
        return 0
    pats = recall_patterns(root)
    if not pats:
        return 0
    sid = str(data.get("session_id") or "nosession")
    tool = str(data.get("tool_name") or "")
    tin = data.get("tool_input") or {}
    cmd = str(tin.get("command") or "") if tool == "Bash" else ""
    path = state_file(sid)
    try:
        marks = json.load(open(path))
    except Exception:
        marks = {}
    now = time.time()
    hit = False
    for kind, (mcp_rx, bash_rx) in pats.items():
        if (mcp_rx and tool and mcp_rx.search(tool)) or (bash_rx and cmd and bash_rx.search(cmd)):
            marks[kind] = now
            hit = True
    if hit:
        json.dump(marks, open(path, "w"))
        return 0
    if tool == "Bash" and is_name_only_listing(cmd):
        return 0
    code_path_re = re.compile(
        r"(\S+" + CODE_EXT + r"|(^|[\s:'\"])(\./)?(" + "|".join(cfg["dirs"]) + r")/)")
    fpath = str(tin.get("file_path") or tin.get("path") or "")
    is_search = (
        tool in ("Grep", "Glob")
        or (tool == "Read" and re.search(CODE_EXT + r"$", fpath))
        or (tool == "Bash" and (SEARCH_RE.search(cmd) or code_path_re.search(cmd)))
    )
    if not is_search:
        return 0
    missing = [k for k in pats if now - marks.get(k, 0) > cfg["window"]]
    if not missing:
        return 0
    memcli = PLUGIN_ROOT / "scripts" / "memory.py"
    need = {
        "graph": f"the code graph (its MCP search, or `python3 {memcli} graph find <name>`)",
        "memory": f"episodic memory (its MCP search, or `python3 {memcli} recall \"<query>\"`)",
    }
    sys.stderr.write(
        "MEMORY-FIRST GATE (.loopkit/memory-first.txt): reading or searching code (any tool, any verb) is blocked "
        "until you have queried memory in this session within the window. Still missing: "
        + "; ".join(need[k] for k in missing)
        + ". Query them for THIS question first, cite what they returned, then read the code.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
