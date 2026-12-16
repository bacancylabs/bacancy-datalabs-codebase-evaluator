from __future__ import annotations
import json
import threading
import time
import uuid
import zipfile
from pathlib import Path

from . import git_ops, http_client, report
from .config import OUTPUT_DIR
from .loc_counter import count_loc
from .platforms import PLATFORMS

JOBS: dict[str, "Job"] = {}
_JOBS_LOCK = threading.Lock()


class Job:
    def __init__(self, job_id: str, total: int):
        self.id = job_id
        self.total = total
        self.done = 0
        self.current_repo = ""
        self.state = "running"  # running | completed | failed
        self.rows: list[dict] = []
        self.error = ""
        self.run_dir: Path | None = None
        self.lock = threading.Lock()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "id": self.id,
                "total": self.total,
                "done": self.done,
                "current_repo": self.current_repo,
                "state": self.state,
                "error": self.error,
                "failures": [r["full_name"] for r in self.rows if r.get("status") != "ok"],
            }


def build_platform(platform_name: str, token: str, email: str | None = None, host: str | None = None):
    cls = PLATFORMS[platform_name]
    if platform_name == "bitbucket":
        return cls(token, email=email)
    if platform_name == "gitlab" and host:
        return cls(token, host=host)
    return cls(token)


def discover_repos(platform, orgs: str | list[str] | None) -> list[dict]:
    """`orgs` may be a single org/group/workspace, a list of several (results
    are merged and de-duplicated by full_name), or empty/None to fall back to
    every repo the token can access directly (GitHub only)."""
    if isinstance(orgs, str):
        orgs = [orgs] if orgs.strip() else []
    org_list = [o.strip() for o in (orgs or []) if o and o.strip()]

    if org_list:
        seen: set[str] = set()
        items: list[dict] = []
        for org in org_list:
            for repo in platform.list_repos(org):
                if repo["full_name"] not in seen:
                    seen.add(repo["full_name"])
                    items.append(repo)
        return items
    if hasattr(platform, "list_accessible_repos"):
        return platform.list_accessible_repos()
    raise ValueError("This platform requires an organisation/group/workspace")


def _analyze_one(platform, full_name: str, use_llm: bool, llm_provider: str, llm_api_key: str, llm_model: str | None) -> dict:
    row = {"platform": platform.name, "full_name": full_name, "status": "ok", "error": ""}
    repo_dir = None
    try:
        meta = platform.repo_meta(full_name)
        row.update({
            "default_branch": meta.get("default_branch"),
            "visibility": meta.get("visibility"),
            "license": meta.get("license"),
            "html_url": meta.get("html_url"),
        })

        languages = platform.languages(full_name)
        row["languages_breakdown"] = languages

        try:
            row["merged_prs"] = platform.merged_pr_count(full_name)
        except Exception:
            row["merged_prs"] = None

        clone_url = platform.clone_url(full_name)
        token_secret = getattr(platform, "token", "")
        repo_dir = git_ops.clone_repo(clone_url, token_secret)

        row.update(git_ops.commit_stats(repo_dir))
        loc = count_loc(repo_dir)
        row.update(loc)

        try:
            from .ai_code_detector import detect as detect_ai_code
            row.update(detect_ai_code(repo_dir))
        except Exception:
            row["ai_code_pct"] = None
            row["ai_tools_found"] = ""

        if languages:
            # API-reported breakdown takes precedence over the clone-derived one when available
            top_lang = max(languages, key=languages.get)
            row["primary_language"] = top_lang
        elif meta.get("_language"):
            row["primary_language"] = meta["_language"]

        if use_llm and llm_api_key:
            try:
                from .llm_classifier import classify
                row.update(classify(repo_dir, row, llm_provider, llm_api_key, model=llm_model))
            except Exception as exc:
                row["llm_description"] = f"(classification skipped: {exc})"
    except TimeoutError as exc:
        row["status"] = "timeout"
        row["error"] = str(exc)
    except Exception as exc:
        row["status"] = "failed"
        row["error"] = git_ops.redact(str(exc), [getattr(platform, "token", "")])
    finally:
        if repo_dir:
            git_ops.cleanup(repo_dir)
    return row


def _run(job: Job, platform, repo_names: list[str],
         use_llm: bool, llm_provider: str, llm_api_key: str, llm_model: str | None):
    try:
        http_client.reset_endpoint_log()
        run_id = time.strftime("%Y%m%d-%H%M%S")
        run_dir = OUTPUT_DIR / f"run-{run_id}-{job.id[:8]}"
        api_dir = run_dir / "api"
        api_dir.mkdir(parents=True, exist_ok=True)
        job.run_dir = run_dir

        for full_name in repo_names:
            with job.lock:
                job.current_repo = full_name
            row = _analyze_one(platform, full_name, use_llm, llm_provider, llm_api_key, llm_model)
            # Derived per-repo (not a single job-wide value) so a run spanning
            # multiple orgs/groups still labels each repo with its own owner.
            row["org_or_workspace"] = full_name.rsplit("/", 1)[0] if "/" in full_name else ""
            with job.lock:
                job.rows.append(row)
                job.done += 1
            safe_name = full_name.replace("/", "__")
            (api_dir / f"{safe_name}.json").write_text(json.dumps(row, indent=2, default=str))

        report.write_csv(job.rows, run_dir / "summary.csv", include_llm=use_llm)
        report.write_xlsx(job.rows, run_dir / "summary.xlsx", include_llm=use_llm)
        (run_dir / "endpoints_used.log").write_text("\n".join(http_client.get_endpoint_log()))

        zip_path = run_dir.with_suffix(".zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for file in run_dir.rglob("*"):
                if file.is_file():
                    zf.write(file, file.relative_to(run_dir.parent))

        with job.lock:
            job.state = "completed"
    except Exception as exc:  # noqa: BLE001 - job thread must never die silently
        with job.lock:
            job.state = "failed"
            job.error = git_ops.redact(str(exc), [getattr(platform, "token", "")])


def start_job(platform_name: str, token: str, repo_names: list[str],
              email: str | None = None, host: str | None = None,
              use_llm: bool = False, llm_provider: str = "openai", llm_api_key: str = "",
              llm_model: str | None = None) -> str:
    if use_llm and llm_api_key:
        # Fail fast: validate the AI provider key BEFORE cloning a single repo,
        # so a bad key is caught in seconds instead of after a full run.
        from .llm_classifier import validate_provider
        validate_provider(llm_provider, llm_api_key)

    platform = build_platform(platform_name, token, email=email, host=host)
    job_id = uuid.uuid4().hex
    job = Job(job_id, total=len(repo_names))
    with _JOBS_LOCK:
        JOBS[job_id] = job
    thread = threading.Thread(
        target=_run,
        args=(job, platform, repo_names, use_llm, llm_provider, llm_api_key, llm_model),
        daemon=True,
    )
    thread.start()
    return job_id


def get_job(job_id: str) -> Job | None:
    with _JOBS_LOCK:
        return JOBS.get(job_id)
