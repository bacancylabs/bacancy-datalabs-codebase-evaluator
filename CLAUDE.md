# Bacancy DataLabs - Codebase Evaluator

This project is a read-only repository evaluator for GitHub / GitLab / Bitbucket Cloud. It clones each selected repo into a throwaway temp directory, computes metrics (commits, contributors, lines of code, merged PR count, language breakdown, and an AI-authored-code estimate from commit markers - `ai_code_pct`), deletes the clone, and writes a summary report. **No source code, diffs, or commit messages are ever written to the output** - only counts and short strings.

If you (Claude) are being asked to "run an analysis", "evaluate these repos", "generate a codebase report", etc. in this directory, this is the tool to use. Everything below runs locally - there is no deployment, no server push, nothing leaves this machine except the read-only API calls to the platform the user already has a token for (and, only if explicitly requested, a bounded evidence packet to OpenAI for the optional AI classification step).

## Before running anything

1. Check whether `secrets/tokens` exists. If not, tell the user to copy the template and fill in their own token themselves in a text editor:
   ```bash
   cp tokens.example secrets/tokens
   ```
   **Do not ask the user to paste their token into the chat, and never read `secrets/tokens` yourself (e.g. via `cat`) to look up its value** - it should flow straight from the file into the script's own `--tokens-file` argument, never through your context window. If the user does paste a token directly into chat anyway, tell them to rotate/revoke it afterward since it's now in the conversation log.
2. Confirm which platform and which org/group/workspace or specific repos they want evaluated, and get explicit confirmation that they're authorized to evaluate those repos before running anything.

## Running it

The `run.sh` script bootstraps a venv and installs dependencies on first use - just run it, no manual setup needed.

**Headless (recommended default - produces the report directly, no browser involved):**
```bash
./run.sh cli --platform github --org my-org --tokens-file secrets/tokens
./run.sh cli --platform github --repo my-org/repo-one --repo my-org/repo-two --tokens-file secrets/tokens
./run.sh cli --platform gitlab --org my-group --tokens-file secrets/tokens
./run.sh cli --platform bitbucket --org my-workspace --tokens-file secrets/tokens
```
Add `--llm` to include the optional AI repo classification (only if the user wants it and `openai_key` is set in `secrets/tokens`).

The script prints progress (`N/total - current repo`) and, when done, the path to the run folder under `outputs/raw-extracts/<run-id>/`, which contains `summary.csv`, `summary.xlsx`, per-repo JSON under `api/`, and a zip of the whole run.

**Browser UI (alternative, if the user prefers clicking through a form instead of flags):**
```bash
./run.sh ui
```
Then open http://127.0.0.1:8900 - same underlying engine, just a form instead of CLI flags.

## After a run

Report back to the user:
- How many repos succeeded / failed / timed out (visible in `summary.csv`'s `status` column)
- The exact path to the output folder and zip
- Do not summarize or quote the contents of `secrets/tokens` or any token value in your response

## Project layout (for context, not something to run)

- `app/platforms/` - GitHub/GitLab/Bitbucket read-only API clients (GET-only, enforced in `app/http_client.py`)
- `app/git_ops.py` - hardened temp clone + commit stats + guaranteed cleanup
- `app/loc_counter.py` - per-language line counting
- `app/ai_code_detector.py` - local, always-on AI-authored-code estimate from commit markers (`ai_code_pct`)
- `app/llm_classifier.py` - optional, opt-in AI classification
- `app/orchestrator.py` - ties it together, used by both `--ui` and CLI
- `README.md` / `SETUP_GUIDE.md` - human-facing docs with full setup/troubleshooting detail
