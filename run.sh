#!/usr/bin/env bash
# Runs the Bacancy DataLabs Codebase Evaluator directly (no Docker needed).
# First run creates .venv and installs requirements. Needs Python 3.10+ and git.
#
# Two modes:
#   ./run.sh ui                                          Local browser UI at http://127.0.0.1:8800
#   ./run.sh cli --platform github --org my-org ...       Headless CLI run, writes the report directly
#
# (Any extra flags after the mode are passed straight through to app.cli;
#  run `./run.sh cli --help` to see all of them.)
set -euo pipefail
cd "$(dirname "$0")"

command -v git >/dev/null || { echo "git not found. Install it first."; exit 1; }

if [[ ! -x .venv/bin/python ]]; then
  echo "creating .venv..."
  "${PYTHON:-python3}" -m venv .venv
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -r requirements.txt || { rm -rf .venv; echo "pip install failed."; exit 1; }
fi

[[ -f secrets/tokens ]] || echo "note: no secrets/tokens file yet - copy tokens.example to secrets/tokens and add your token."

mode="${1:-}"
case "$mode" in
  ui)
    shift
    exec .venv/bin/python -m app.cli --ui "$@"
    ;;
  cli)
    shift
    exec .venv/bin/python -m app.cli "$@"
    ;;
  "")
    echo "Usage:"
    echo "  ./run.sh ui                                      # browser UI at http://127.0.0.1:8800"
    echo "  ./run.sh cli --platform github --org my-org ...  # headless run, writes the report directly"
    exit 1
    ;;
  *)
    # Backward-compatible: treat unrecognised first args as CLI flags.
    exec .venv/bin/python -m app.cli "$@"
    ;;
esac
