# Bacancy DataLabs - Codebase Evaluator

A read-only repository evidence extractor with a local browser UI, built for Bacancy DataLabs to share codebase evaluation reports with the agency. Analyses GitHub, GitLab or Bitbucket Cloud repositories (via a token) and produces a **metadata-only** spreadsheet + archive - no source code, commit messages, or diffs are ever written to the output.

This is an independent implementation (not a fork or derivative of any third party's tool) built specifically for internal Bacancy use.

## Quick start (Docker)

```bash
mkdir -p secrets && cp tokens.example secrets/tokens && chmod 600 secrets/tokens
# edit secrets/tokens with real values
cp .env.example .env   # optional, only if you want to change the port
docker compose up --build
```

Open [http://localhost:8900](http://localhost:8900).

## Token setup

Put one `key=value` line per credential in `secrets/tokens`. The key name is whatever you type into the UI's "token key name" field.

| Platform | Token type | Scopes needed |
|---|---|---|
| GitHub | Classic PAT | `repo`, `read:org` |
| GitLab | Classic PAT (not fine-grained) | `read_api` **and** `read_repository`, Reporter role+ |
| Bitbucket Cloud | Atlassian scoped API token, or workspace/repo access token | `read:repository:bitbucket`, `read:pullrequest:bitbucket` |
| OpenAI | Only if the optional AI classification step is enabled | n/a |

You can also just paste a token directly into the UI's token field instead of using the file - it is never written to disk by this app, only held in memory for the duration of the run.

## What it does

1. You supply a token. For GitHub/GitLab, click **Load organisations** to list every org/group the token belongs to as a checkbox list - tick any number of them to combine repos from several orgs/groups into one run (or leave all unticked, with the field blank, for GitHub to load every repo your token can access directly). Typing a name into the Organisation field manually is combined with whatever's ticked. Bitbucket has no account-wide discovery, so the workspace slug must be typed in.
2. All repos load pre-checked. For accounts with 1000+ repos, a search box appears above the list (once more than 10 repos load) to filter by name while excluding a handful - it only hides rows from view, it never changes what's checked, so your selections survive searching for something else.
3. The tool lists repositories, then for each one:
   - pulls read-only metadata from the platform's API (visibility, default branch, language breakdown, merged PR/MR count)
   - does a temporary `git clone` of the repo, computes commit/contributor counts and per-language line counts
   - scans that same clone's commit history for AI-tool authorship markers (see [AI-authored code estimate](#ai-authored-code-estimate-ai_code_pct) below), then **deletes the clone**
   - optionally (off by default) sends a small bounded evidence packet - a README excerpt and a few short code snippets, never full files - to an LLM API to guess the repo's type/industry
4. Writes `summary.csv`, `summary.xlsx`, one JSON metadata file per repo, an `endpoints_used.log` of every API call made, and a zip of the whole run to `outputs/raw-extracts/`.

## AI-authored code estimate (`ai_code_pct`)

Every run (no checkbox, no API key, fully local) adds two columns:

| Column | Meaning |
|---|---|
| `ai_code_pct` | % of lines added across the repo's commit history that came from a commit explicitly tagged as AI-assisted |
| `ai_tools_found` | which tools were detected, e.g. `Claude, GitHub Copilot` |

**How it's computed:** many AI coding tools (Claude Code, GitHub Copilot, Cursor, Devin, etc.) stamp a visible marker on the commits they help produce - a `Co-Authored-By:` trailer, or a known bot identity as author/committer. The tool reads every commit already present in the clone, checks each one for such a marker, sums the lines added by marked commits, and divides by total lines added across all commits.

**The honest limit:** this can only count code where the tool labelled itself. AI-assisted code committed without that label is invisible to it. So `ai_code_pct` is a **floor, not a ceiling** - the true figure can only be equal to or higher than what's reported, never lower. It's a precise, evidence-based number, just not a complete one. See `app/ai_code_detector.py` for the exact patterns matched.

## Endpoints used (all GET, read-only)

The HTTP client in `app/http_client.py` only exposes a `get()` function - there is no code path capable of sending a write request to any platform.

- **GitHub** - `/user`, `/user/orgs`, `/user/repos`, `/orgs/:org/repos`, `/repos/:full_name`, `/repos/:full_name/languages`, `/search/issues` (merged PR count), plus `git clone` over HTTPS
- **GitLab** - `/user`, `/groups`, `/groups/:id/projects`, `/projects/:id`, `/projects/:id/languages`, `/projects/:id/merge_requests`, plus `git clone` over HTTPS
- **Bitbucket** - `/user`, `/repositories/:workspace`, `/repositories/:workspace/:repo`, `/repositories/:workspace/:repo/pullrequests`, plus `git clone` over HTTPS
- **OpenAI** (only if the AI classification checkbox/flag is used) - `chat.completions.create`

Every run's `endpoints_used.log` lists the exact calls made for that run, so it can be handed to a security reviewer without reading the code.

## Privacy / security notes

- Never commit `secrets/`, `tokens`, or `.env`.
- Cloned repos live in a throwaway temp directory and are deleted immediately after metrics are collected (success or failure) - see `app/git_ops.py: cleanup()`.
- Git hooks and `core.fsmonitor` are disabled on every clone, so a hook shipped inside an analysed repo cannot execute on this machine.
- The UI binds to `localhost` only via the Docker port mapping.
- The optional LLM step is off unless explicitly enabled, and only ever sends bounded excerpts (README ≤3000 chars, up to 4 source snippets ≤1200 chars each) - never a full file, never the token.
- `summary.csv` / `summary.xlsx` / per-repo JSON contain counts and short strings only; nothing in the output can be used to reconstruct source code.

## Local development (without Docker)

`run.sh` bootstraps a venv and installs dependencies on first use - no manual setup needed. It supports two modes:

```bash
cp tokens.example secrets/tokens   # then edit it with real values
./run.sh ui                        # browser UI at http://127.0.0.1:8900
```

Headless CLI mode (no browser - prints progress and the output path directly; this is also the mode to use if you're asking a local Claude Code session to run an evaluation for you, see `CLAUDE.md`):

```bash
./run.sh cli --platform github --org my-org --tokens-file secrets/tokens
./run.sh cli --platform github --repo my-org/repo-one --repo my-org/repo-two --tokens-file secrets/tokens
./run.sh cli --platform github --org my-org --llm --tokens-file secrets/tokens   # include AI classification
```

## Repository layout

| Path | Purpose |
|---|---|
| `app/http_client.py` | GET-only HTTP wrapper; logs every endpoint called |
| `app/platforms/` | GitHub / GitLab / Bitbucket read-only API clients |
| `app/git_ops.py` | Hardened temp clone + commit/contributor stats + guaranteed cleanup |
| `app/loc_counter.py` | Per-language line counting (no external binary dependency) |
| `app/ai_code_detector.py` | Local, always-on AI-authored-code estimate from commit markers (`ai_code_pct`) |
| `app/llm_classifier.py` | Optional, opt-in AI repo classification with bounded evidence |
| `app/report.py` | `summary.csv` / `summary.xlsx` writers |
| `app/orchestrator.py` | Ties discovery + per-repo analysis + report together; background job tracking for the UI |
| `app/ui_server.py` | Local browser UI (stdlib `http.server`, no extra web framework) |
| `app/cli.py` | Entry point for both `--ui` and direct CLI runs |

## Known limitations (MVP scope)

- No duplicate-commit / cross-repo fingerprinting (the LH2 tool's "duplicate %" feature) - can be added later if the agency needs it.
- No Perforce / SVN / Mercurial / Plastic support - GitHub, GitLab, Bitbucket Cloud only.
- LOC counting is extension-based (no comment/blank-line stripping) - good enough for relative sizing, not a precise SLOC count.
- Bitbucket Cloud has no account-wide repo discovery; a workspace slug is always required.
