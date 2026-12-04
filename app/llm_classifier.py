from __future__ import annotations
"""Optional repo classification via an LLM API. Off unless the caller passes
an api_key explicitly (UI checkbox / --llm flag). Sends only a small, bounded
evidence packet - never full source, never secrets, never the whole README.

Supports multiple providers (OpenAI, xAI/Grok, Anthropic/Claude, Google/Gemini)
behind one interface. `validate_provider()` does a cheap, no-op auth check and
is meant to be called BEFORE any repo is cloned, so a bad key is caught in
seconds instead of surfacing only after a full multi-repo run completes.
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
Do not invent facts. Do not reproduce source code, secrets, or long text.
Respond with raw JSON only - no markdown code fences, no prose before or after."""

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "xai": "grok-4-fast",
    "anthropic": "claude-haiku-4-5-20251001",
    "gemini": "gemini-2.0-flash",
}

ALLOWED_PROVIDERS = set(DEFAULT_MODELS)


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


def _extract_json(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    return text.strip()


# --- per-provider calls -----------------------------------------------------

def _call_openai(system_prompt: str, user_content: str, api_key: str, model: str) -> str:
    from openai import OpenAI
    client = OpenAI(api_key=api_key)
    completion = client.chat.completions.create(
        model=model, temperature=0, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_content}],
    )
    return completion.choices[0].message.content or "{}"


def _call_xai(system_prompt: str, user_content: str, api_key: str, model: str) -> str:
    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url="https://api.x.ai/v1")
    completion = client.chat.completions.create(
        model=model, temperature=0, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_content}],
    )
    return completion.choices[0].message.content or "{}"


def _call_anthropic(system_prompt: str, user_content: str, api_key: str, model: str) -> str:
    from anthropic import Anthropic
    client = Anthropic(api_key=api_key)
    # `temperature` is passed via extra_body rather than as a direct kwarg:
    # some SDK releases have dropped/renamed top-level sampling kwargs between
    # major versions, but extra_body always forwards straight into the request
    # body regardless of what the installed SDK's typed surface models.
    message = client.messages.create(
        model=model, max_tokens=600,
        system=system_prompt,
        messages=[{"role": "user", "content": user_content}],
        extra_body={"temperature": 0},
    )
    return "".join(getattr(block, "text", "") for block in message.content)


def _call_gemini(system_prompt: str, user_content: str, api_key: str, model: str) -> str:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=user_content,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0,
            response_mime_type="application/json",
        ),
    )
    return response.text or "{}"


_PROVIDER_CALLS = {
    "openai": _call_openai,
    "xai": _call_xai,
    "anthropic": _call_anthropic,
    "gemini": _call_gemini,
}


# --- validation (fail fast, before any repo is cloned) ----------------------

def validate_provider(provider: str, api_key: str) -> None:
    """Raises RuntimeError immediately if the key doesn't work. Must be called
    before starting a run so a bad key is caught in seconds, not after a full
    multi-repo analysis has already run."""
    if provider not in ALLOWED_PROVIDERS:
        raise RuntimeError(f"Unknown AI provider '{provider}'. Choose one of: {', '.join(sorted(ALLOWED_PROVIDERS))}")
    try:
        if provider == "openai":
            from openai import OpenAI
            OpenAI(api_key=api_key).models.list()
        elif provider == "xai":
            from openai import OpenAI
            OpenAI(api_key=api_key, base_url="https://api.x.ai/v1").models.list()
        elif provider == "anthropic":
            from anthropic import Anthropic
            Anthropic(api_key=api_key).models.list()
        elif provider == "gemini":
            from google import genai
            client = genai.Client(api_key=api_key)  # kept alive for the whole call below
            next(iter(client.models.list()), None)
    except Exception as exc:
        raise RuntimeError(f"{provider} API key did not validate: {exc}") from exc


# --- classification ----------------------------------------------------------

def classify(repo_dir: Path, row: dict, provider: str, api_key: str, model: str | None = None) -> dict:
    model = model or DEFAULT_MODELS.get(provider, DEFAULT_MODELS["openai"])
    evidence = build_evidence(repo_dir, row)
    user_content = json.dumps(evidence, ensure_ascii=False)

    call = _PROVIDER_CALLS.get(provider)
    if call is None:
        raise RuntimeError(f"Unknown AI provider '{provider}'")
    raw = call(SYSTEM_PROMPT, user_content, api_key, model)

    data = json.loads(_extract_json(raw) or "{}")
    allowed_types = {"backend", "frontend", "fullstack", "mobile", "data_ml", "library_sdk", "infra_devops", "other"}
    repo_type = str(data.get("repo_type", "other")).strip().lower()
    signals = data.get("ai_authorship_signals", [])
    if not isinstance(signals, list):
        signals = [str(signals)]
    return {
        "llm_provider": provider,
        "llm_repo_type": repo_type if repo_type in allowed_types else "other",
        "llm_industry_domain": str(data.get("industry_domain", "unknown")).strip() or "unknown",
        "llm_description": str(data.get("description", "")).strip(),
        "llm_ai_signals": json.dumps([str(s).strip() for s in signals if str(s).strip()]),
    }
