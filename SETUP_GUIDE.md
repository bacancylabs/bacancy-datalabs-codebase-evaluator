# Bacancy DataLabs - Codebase Evaluator
### Setup guide (share this file with anyone who needs to run the tool)

This tool scans GitHub / GitLab / Bitbucket repositories and produces a read-only evaluation report (spreadsheet + zip). **No source code is stored in the output** - only counts, stats and summaries. Everything runs on your own computer; nothing is uploaded anywhere except the standard API calls to the platform you already have a token for.

There are two ways to run it. Pick whichever matches what you already have installed.

| | Option A - Claude Code | Option B - Docker |
|---|---|---|
| Best if | You already have Claude Code on your machine | You don't, or you'd rather click through a form in a browser |
| Needs installing | Python 3 + git (usually already present on Mac/Linux) | Docker Desktop |
| How you run it | Just ask Claude, in plain English, to run the evaluation | Open http://localhost:8900 and fill in a form |

---

## Step 0 - Get the tool (needed for either option)

Open a terminal and clone the repo to wherever you want it to live:

```bash
git clone https://github.com/bacancylabs/bacancy-datalabs-codebase-evaluator.git
cd bacancy-datalabs-codebase-evaluator
```

If `git` isn't installed: install it from https://git-scm.com/downloads, then repeat the command above. (No `git` yet and don't want to install it either? Use GitHub's "Code → Download ZIP" button on the repo page instead, then unzip it and open that folder in a terminal.)

---

## Option A - Run it via Claude Code (no Docker needed)

1. Make sure you're inside the cloned folder from Step 0 above.
2. Open that folder in Claude Code (`claude` in a terminal `cd`'d into the folder, or "Open folder" in the Claude Code app/IDE extension).
3. Copy the token template and add your real token in a text editor (not in the Claude chat):
   ```bash
   cp tokens.example secrets/tokens
   ```
   Open `secrets/tokens` and fill in the line for your platform (see [Getting a token](#getting-a-token) if you don't have one).
4. Just ask Claude, for example:
   > "Run a codebase evaluation on the `my-org` GitHub org using the token in secrets/tokens, and tell me where the report ends up."

   Claude already has a `CLAUDE.md` in this folder telling it exactly how to run `./run.sh cli ...` and where the output goes - you don't need to know the flags yourself.
5. Claude will report back the pass/fail count and the path to the report. The files are in `outputs/raw-extracts/<run-id>/` - open `summary.xlsx` or `summary.csv` directly, or grab the `.zip`.

That's it - skip straight to [Getting a token](#getting-a-token) / [Troubleshooting](#troubleshooting) below if needed, or keep reading for the Docker option.

---

## Option B - Run it via Docker + browser

### What you need
- A computer with **Docker Desktop** installed
- This tool cloned to your machine (see [Step 0](#step-0---get-the-tool-needed-for-either-option) above)
- A **read-only access token** for the platform whose repos you want to evaluate - see [Getting a token](#getting-a-token) below if you don't have one yet

### Step 1 - Install Docker Desktop

- **Windows / Mac:** go to https://www.docker.com/products/docker-desktop/, download, install.
- Open Docker Desktop and wait until it shows **Running**. Leave it open in the background.

### Step 2 - Open a terminal in this folder

**Mac:** Open Finder → navigate to the `bacancy-datalabs-codebase-evaluator` folder → right-click it → **Services → New Terminal at Folder** (or open Terminal and `cd` into it).

**Windows:** Open the folder in File Explorer → click the address bar → type `cmd` → press Enter.

Confirm you're in the right place:
```bash
ls
```
You should see files like `Dockerfile`, `docker-compose.yml`, `README.md`.

### Step 3 - Add your token

1. Copy the token template:
   ```bash
   mkdir -p secrets
   cp tokens.example secrets/tokens
   ```
2. Open `secrets/tokens` in any text editor (Notepad / TextEdit / VS Code).
3. Paste your token on the matching line, for example:
   ```
   github_token=ghp_your_real_token_here
   ```
4. Save and close. **Never share this file or commit it anywhere.**

(Don't have a token yet? See [Getting a token](#getting-a-token) below.)

### Step 4 - Start the app

```bash
docker compose up --build
```

Wait until the terminal shows the container running (first run takes a minute or two to download/build; later runs are fast). Leave this terminal window open while you use the tool.

### Step 5 - Open it in your browser

Go to **http://localhost:8900**

### Step 6 - Run an analysis

1. Choose your **Platform** (GitHub / GitLab / Bitbucket).
2. In **Token key name**, type the key you used in `secrets/tokens` (e.g. `github_token`) - leave the "Token" field blank since you already put it in the file. (Or just paste the token directly into the Token field instead - either works.)
3. Enter your **Organisation / Group / Workspace** name, or leave it blank (GitHub only) to load every repo your token can access.
4. Click **Load repositories**, then tick the ones you want evaluated.
5. Optional: tick the AI classification checkbox if you want a short AI-generated guess at each repo's type/industry (requires an OpenAI key in `secrets/tokens` as `openai_key=...`). Leave unchecked to skip it entirely - this keeps the whole run fully offline aside from the platform's own API.
6. Click **Run analysis** and watch the progress line.
7. When it says **completed**, download links appear for `summary.csv`, `summary.xlsx`, and `archive.zip`.

Results are also saved on your computer at:
```
bacancy-datalabs-codebase-evaluator/outputs/raw-extracts/
```

### Step 7 - Stop the app when done

Press `Ctrl+C` in the terminal, then:
```bash
docker compose down
```

---

## Getting a token

**GitHub:** github.com → profile photo → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token → scopes `repo` + `read:org` → copy it (starts `ghp_...`).

**GitLab:** gitlab.com → avatar → Edit profile → Access Tokens → scopes `read_api` + `read_repository` → copy it (starts `glpat-...`). You need Reporter role or higher on the group.

**Bitbucket Cloud:** bitbucket.org → avatar → Personal settings → API tokens → scopes `read:repository:bitbucket` + `read:pullrequest:bitbucket` → copy it (starts `ATATT...`), and note your Atlassian account email.

Only use a token for repositories you're authorized to evaluate.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Browser won't load localhost:8900 | Confirm Docker Desktop is running; try http://127.0.0.1:8900 instead |
| "Missing '...' in tokens file" | Check the key name in `secrets/tokens` matches exactly what you typed in the UI |
| No repositories listed | Double-check the token value and the org/group/workspace name |
| `docker compose up` fails right away | Make sure Docker Desktop shows "Running" before retrying |
| Need to re-run cleanly | `docker compose down` then `docker compose up --build` again |

---

## What this tool does *not* do
- Does not write anything back to GitHub/GitLab/Bitbucket (read-only, `GET` calls only)
- Does not store source code, commit messages, or diffs in its output
- Does not send anything to Bacancy or any third party, except the AI classification step if you explicitly enable it (and that only sends a small bounded excerpt to OpenAI, never your token)
