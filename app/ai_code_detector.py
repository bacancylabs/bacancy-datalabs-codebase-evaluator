from __future__ import annotations
"""Counts how much of a repo's code came from commits that an AI coding tool
explicitly labelled itself on (a `Co-Authored-By:` trailer, or a known bot
identity as author/committer). Fully local - only reads git history that is
already on disk from the clone; no network call, no LLM, no API key needed.

This is a FLOOR, not a measurement: a commit made with AI help but never
labelled is invisible to this. The percentage can only be understated,
never overstated.
"""
import re
import subprocess

_SEP = "\x01"
_END = "\x02"

# (pattern matched against the commit message body, tool name)
_TRAILER_PATTERNS = [
    (re.compile(r"co-authored-by:.*claude", re.I), "Claude"),
    (re.compile(r"co-authored-by:.*copilot", re.I), "GitHub Copilot"),
    (re.compile(r"co-authored-by:.*cursor", re.I), "Cursor"),
    (re.compile(r"co-authored-by:.*codex", re.I), "Codex"),
    (re.compile(r"co-authored-by:.*devin", re.I), "Devin"),
    (re.compile(r"co-authored-by:.*gemini", re.I), "Gemini"),
    (re.compile(r"co-authored-by:.*aider", re.I), "Aider"),
    (re.compile(r"co-authored-by:.*windsurf", re.I), "Windsurf"),
    (re.compile(r"generated[ -]with.*claude", re.I), "Claude"),
    (re.compile(r"generated[ -]with.*cursor", re.I), "Cursor"),
    (re.compile(r"generated[ -]with.*copilot", re.I), "GitHub Copilot"),
]

# (pattern matched against author/committer name+email, tool name)
_IDENTITY_PATTERNS = [
    (re.compile(r"noreply@anthropic\.com", re.I), "Claude"),
    (re.compile(r"copilot-swe-agent", re.I), "GitHub Copilot"),
    (re.compile(r"copilot\[bot\]", re.I), "GitHub Copilot"),
    (re.compile(r"devin-ai-integration", re.I), "Devin"),
    (re.compile(r"google-labs-jules", re.I), "Gemini"),
    (re.compile(r"cursoragent", re.I), "Cursor"),
]


def _match_tools(text: str, patterns) -> set[str]:
    found = set()
    for pattern, tool in patterns:
        if pattern.search(text):
            found.add(tool)
    return found


def _run_git(repo_dir, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo_dir), *args],
        check=True, capture_output=True, text=True, timeout=180,
    )
    return result.stdout


def _ai_tagged_commits(repo_dir) -> dict[str, set[str]]:
    """hash -> set of tool names, for every commit carrying an AI-tool marker."""
    out = _run_git(
        repo_dir, "log", "HEAD",
        f"--format={_SEP}%H{_SEP}%an{_SEP}%ae{_SEP}%cn{_SEP}%ce{_SEP}%B{_END}",
    )
    tagged: dict[str, set[str]] = {}
    for block in out.split(_END):
        block = block.strip("\n")
        if not block.strip():
            continue
        parts = block.split(_SEP)
        if len(parts) < 6:
            continue
        _, commit_hash, author_name, author_email, committer_name, committer_email = parts[:6]
        message = _SEP.join(parts[6:])
        identity_text = f"{author_name} {author_email} {committer_name} {committer_email}"
        tools = _match_tools(message, _TRAILER_PATTERNS) | _match_tools(identity_text, _IDENTITY_PATTERNS)
        if tools:
            tagged[commit_hash.strip()] = tools
    return tagged


def _lines_added_per_commit(repo_dir) -> dict[str, int]:
    out = _run_git(repo_dir, "log", "HEAD", "--no-merges", "--format=%H", "--numstat")
    added: dict[str, int] = {}
    current = None
    for line in out.splitlines():
        if re.fullmatch(r"[0-9a-f]{40}", line.strip()):
            current = line.strip()
            added.setdefault(current, 0)
            continue
        if current is None or not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) >= 2 and cols[0].isdigit():
            added[current] += int(cols[0])
    return added


def detect(repo_dir) -> dict:
    tagged = _ai_tagged_commits(repo_dir)
    lines_by_commit = _lines_added_per_commit(repo_dir)

    total_lines = sum(lines_by_commit.values())
    ai_lines = sum(n for commit_hash, n in lines_by_commit.items() if commit_hash in tagged)

    tools_found = set()
    for tools in tagged.values():
        tools_found |= tools

    pct = round((ai_lines / total_lines) * 100, 1) if total_lines > 0 else 0.0
    return {
        "ai_code_pct": pct,
        "ai_tools_found": ", ".join(sorted(tools_found)) if tools_found else "",
    }
