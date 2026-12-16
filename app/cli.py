from __future__ import annotations
import argparse
import sys
import time

from . import orchestrator
from .config import read_tokens_file, DEFAULT_TOKENS_FILE


def main():
    parser = argparse.ArgumentParser(description="Bacancy DataLabs - Codebase Evaluator")
    parser.add_argument("--ui", action="store_true", help="Start the local browser UI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8900)

    parser.add_argument("--platform", choices=["github", "gitlab", "bitbucket"])
    parser.add_argument("--org", action="append", default=[], help="Org / group / workspace slug, repeatable for multiple orgs")
    parser.add_argument("--repo", action="append", default=[], help="owner/repo, repeatable")
    parser.add_argument("--token-name", default=None)
    parser.add_argument("--tokens-file", default=str(DEFAULT_TOKENS_FILE))
    parser.add_argument("--llm", action="store_true")
    parser.add_argument("--llm-provider", default="openai", choices=["openai", "xai", "anthropic", "gemini"])
    parser.add_argument("--llm-model", default=None, help="Override the default model for the chosen provider")
    args = parser.parse_args()

    if args.ui:
        from . import ui_server
        ui_server.serve(args.host, args.port)
        return

    if not args.platform:
        parser.error("--platform is required outside --ui mode")

    tokens = read_tokens_file(__import__("pathlib").Path(args.tokens_file))
    key = args.token_name or f"{args.platform}_token"
    if key not in tokens:
        sys.exit(f"Missing '{key}' in {args.tokens_file}")
    token = tokens[key]

    platform = orchestrator.build_platform(args.platform, token, email=tokens.get("bitbucket_email"))
    repo_names = args.repo or [r["full_name"] for r in orchestrator.discover_repos(platform, args.org)]
    print(f"Analysing {len(repo_names)} repositories...")

    try:
        # Validates the AI key up front (before cloning anything) when --llm
        # is set - an invalid key exits here immediately, not after the run.
        job_id = orchestrator.start_job(
            args.platform, token, repo_names,
            email=tokens.get("bitbucket_email"), use_llm=args.llm,
            llm_provider=args.llm_provider, llm_api_key=tokens.get(f"{args.llm_provider}_key", ""),
            llm_model=args.llm_model,
        )
    except RuntimeError as exc:
        sys.exit(f"Aborted before starting: {exc}")
    job = orchestrator.get_job(job_id)
    while job.snapshot()["state"] == "running":
        snap = job.snapshot()
        print(f"\r{snap['done']}/{snap['total']} - {snap['current_repo']}", end="", flush=True)
        time.sleep(2)
    print()
    snap = job.snapshot()
    if snap["state"] == "failed":
        sys.exit(f"Run failed: {snap['error']}")
    print(f"Done. Output written to {job.run_dir}")


if __name__ == "__main__":
    main()
