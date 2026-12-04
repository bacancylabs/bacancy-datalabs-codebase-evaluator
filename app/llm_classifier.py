from __future__ import annotations
"""Optional repo classification via an LLM API. Off unless the caller passes
an api_key explicitly (UI checkbox / --llm flag). Sends only a small, bounded
evidence packet - never full source, never secrets, never the whole README.
"""
import json
from pathlib import Path

from .config import EXT_LANGUAGE, SKIP_DIRS

SOURCE_EXTENSIONS = {ext for ext in EXT_LANGUAGE if ext != ".md"}

SYSTEM_PROMPT = """You classify a software repository from limited evidence.
Return JSON only, with exactly these keys:
- repo_type: exactly one of backend, frontend, fullstack, mobile, data_ml, library_sdk, infra_devops, other.
- industry_domain: concise industry/domain guess, or "unknown".
- description: one concise sentence describing what the repo appears to do.
- ai_authorship_signals: JSON array of short, evidence-based observations only
  (e.g. commit trailers naming an AI tool). Do not claim AI generation as fact.
Do not invent facts. Do not reproduce source code, secrets, or long text."""


def build_evidence(repo_dir: Path, row: dict) -> dict:
    readme = ""
    samples = []
    for path in sorted(repo_dir.rglob("*")):
        if path.is_dir() or any(p in SKIP_DIRS for p in path.relative_to(repo_dir).parts):
            continue
        name = path.name.lower()
        if name.startswith("readme") and not readme:
            try:
                readme = path.read_text(encoding="utf-8", errors="ignore")[:3000]
            except OSError:
                pass
        elif (
            len(samples) < 4
            and path.suffix.lower() in SOURCE_EXTENSIONS
            and "test" not in path.as_posix().lower()
            and path.stat().st_size <= 200_000
        ):
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")[:1200]
            except OSError:
                continue
            if content:
                samples.append({"path": path.relative_to(repo_dir).as_posix(), "content": content})

    return {
        "repository": {
            "primary_language": row.get("primary_language"),
            "loc_total": row.get("loc_total"),
            "total_commits": row.get("total_commits"),
            "has_tests": row.get("has_tests"),
        },
        "readme_excerpt": readme,
        "source_excerpts": samples,
    }


def classify(repo_dir: Path, row: dict, api_key: str, model: str = "gpt-4o-mini") -> dict:
    from openai import OpenAI

    evidence = build_evidence(repo_dir, row)
    client = OpenAI(api_key=api_key)
    completion = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)},
        ],
    )
    data = json.loads(completion.choices[0].message.content or "{}")
    allowed = {"backend", "frontend", "fullstack", "mobile", "data_ml", "library_sdk", "infra_devops", "other"}
    repo_type = str(data.get("repo_type", "other")).strip().lower()
    signals = data.get("ai_authorship_signals", [])
    if not isinstance(signals, list):
        signals = [str(signals)]
    return {
        "llm_repo_type": repo_type if repo_type in allowed else "other",
        "llm_industry_domain": str(data.get("industry_domain", "unknown")).strip() or "unknown",
        "llm_description": str(data.get("description", "")).strip(),
        "llm_ai_signals": json.dumps([str(s).strip() for s in signals if str(s).strip()]),
    }
