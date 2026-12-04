from __future__ import annotations
import os
from pathlib import Path

APP_NAME = "Bacancy DataLabs - Codebase Evaluator"

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "outputs" / "raw-extracts"
DEFAULT_TOKENS_FILE = Path(os.environ.get("DEFAULT_TOKENS_FILE", ROOT / "secrets" / "tokens"))

CLONE_TIMEOUT_SECONDS = int(os.environ.get("CLONE_TIMEOUT_SECONDS", "600"))
LOC_MAX_FILE_BYTES = int(os.environ.get("LOC_MAX_FILE_BYTES", "2000000"))

SKIP_DIRS = {
    ".git", "node_modules", "vendor", "dist", "build", ".venv", "venv",
    "__pycache__", ".tox", ".mypy_cache", "target", "bin", "obj",
    ".next", ".nuxt", "coverage", ".gradle",
}

EXT_LANGUAGE = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".java": "Java", ".kt": "Kotlin", ".go": "Go", ".rb": "Ruby",
    ".php": "PHP", ".cs": "C#", ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++",
    ".cc": "C++", ".m": "Objective-C", ".swift": "Swift", ".rs": "Rust", ".scala": "Scala",
    ".sh": "Shell", ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "SCSS",
    ".less": "LESS", ".sql": "SQL", ".yml": "YAML", ".yaml": "YAML", ".json": "JSON",
    ".xml": "XML", ".vue": "Vue", ".dart": "Dart", ".ex": "Elixir", ".exs": "Elixir",
    ".erl": "Erlang", ".pl": "Perl", ".r": "R", ".lua": "Lua", ".groovy": "Groovy",
    ".md": "Markdown",
}

TEST_MARKERS = ("test", "tests", "spec", "specs", "__tests__")

def read_tokens_file(path: Path) -> dict:
    tokens = {}
    if not path.exists():
        return tokens
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        tokens[key.strip()] = value.strip()
    return tokens
