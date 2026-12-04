from __future__ import annotations
"""Counts lines per language by walking the working tree. Deliberately simple
(extension-based, no parsing) so the tool has no external binary dependency.
Only counts are ever kept - file contents are read in memory to count
newlines and then discarded; nothing is written to the report but numbers.
"""
from pathlib import Path

from .config import EXT_LANGUAGE, LOC_MAX_FILE_BYTES, SKIP_DIRS, TEST_MARKERS


def _is_probably_binary(sample: bytes) -> bool:
    return b"\0" in sample


def count_loc(repo_dir: Path) -> dict:
    by_language: dict[str, int] = {}
    total_loc = 0
    has_tests = False
    file_count = 0

    for path in repo_dir.rglob("*"):
        if path.is_dir():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(repo_dir).parts):
            continue
        rel = path.relative_to(repo_dir).as_posix().lower()
        if any(marker in rel for marker in TEST_MARKERS):
            has_tests = True

        ext = path.suffix.lower()
        language = EXT_LANGUAGE.get(ext)
        if not language:
            continue
        try:
            if path.stat().st_size > LOC_MAX_FILE_BYTES:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if _is_probably_binary(raw[:2048]):
            continue
        lines = raw.count(b"\n") + (1 if raw and not raw.endswith(b"\n") else 0)
        by_language[language] = by_language.get(language, 0) + lines
        total_loc += lines
        file_count += 1

    primary_language = max(by_language, key=by_language.get) if by_language else None
    return {
        "loc_total": total_loc,
        "loc_by_language": by_language,
        "primary_language": primary_language,
        "has_tests": has_tests,
        "file_count": file_count,
    }
