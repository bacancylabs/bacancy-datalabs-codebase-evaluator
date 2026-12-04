from __future__ import annotations
"""Clone a repo into a throwaway temp dir, collect commit/contributor stats,
and guarantee cleanup. No command here ever writes to the remote: only
`clone` and local, read-only `log`/`rev-list`/`shortlog` are used.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import CLONE_TIMEOUT_SECONDS

# Disables repo-supplied hooks and fsmonitor so a cloned repo cannot execute
# anything on this machine, and keeps git from ever blocking on a credential
# prompt for a repo the token can't actually reach.
_GIT_ENV_SAFE_ARGS = [
    "-c", "core.hooksPath=/dev/null",
    "-c", "core.fsmonitor=false",
]


def redact(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


def clone_repo(clone_url: str, secret: str) -> Path:
    tmpdir = Path(tempfile.mkdtemp(prefix="bdl-profiler-"))
    cmd = ["git", *_GIT_ENV_SAFE_ARGS, "clone", "--quiet", "--no-tags", clone_url, str(tmpdir)]
    try:
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            timeout=CLONE_TIMEOUT_SECONDS,
            env={"GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise TimeoutError(f"clone exceeded {CLONE_TIMEOUT_SECONDS}s") from exc
    except subprocess.CalledProcessError as exc:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise RuntimeError(redact(exc.stderr or str(exc), [secret])) from exc
    return tmpdir


def _run_git(repo_dir: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *_GIT_ENV_SAFE_ARGS, "-C", str(repo_dir), *args],
        check=True, capture_output=True, text=True, timeout=120,
    )
    return result.stdout.strip()


def commit_stats(repo_dir: Path) -> dict:
    total_commits = int(_run_git(repo_dir, "rev-list", "--count", "HEAD") or 0)
    shortlog = _run_git(repo_dir, "shortlog", "-sne", "HEAD")
    contributors = len([l for l in shortlog.splitlines() if l.strip()])
    first_commit_date = _run_git(repo_dir, "log", "--reverse", "--format=%ad", "--date=short", "-1")
    last_commit_date = _run_git(repo_dir, "log", "-1", "--format=%ad", "--date=short")
    default_branch = _run_git(repo_dir, "rev-parse", "--abbrev-ref", "HEAD")
    return {
        "total_commits": total_commits,
        "contributors": contributors,
        "first_commit_date": first_commit_date or None,
        "last_commit_date": last_commit_date or None,
        "measured_branch": default_branch or None,
    }


def cleanup(repo_dir: Path) -> None:
    shutil.rmtree(repo_dir, ignore_errors=True)
