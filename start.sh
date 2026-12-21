#!/bin/sh
# Start CCAT Prep on macOS or Linux: ./start.sh
# Installs uv if needed (uv then installs Python 3.13 and the app's packages), and opens your browser.
set -u
cd "$(dirname "$0")" || exit 1

say() { printf '[ccat-prep] %s\n' "$*"; }

find_uv() {
  if command -v uv >/dev/null 2>&1; then return 0; fi
  for dir in "$HOME/.local/bin" "$HOME/.cargo/bin"; do
    if [ -x "$dir/uv" ]; then
      PATH="$dir:$PATH"
      export PATH
      return 0
    fi
  done
  return 1
}

if ! find_uv; then
  say "First time setup: installing uv (a small tool that installs Python for CCAT Prep)..."
  if command -v curl >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
  elif command -v wget >/dev/null 2>&1; then
    wget -qO- https://astral.sh/uv/install.sh | sh
  else
    say "CCAT Prep needs curl or wget to install uv, and neither was found."
    say "Install uv yourself from https://docs.astral.sh/uv/ and run ./start.sh again."
    exit 1
  fi
  if ! find_uv; then
    say "uv was installed, but this terminal cannot find it yet."
    say "Close this terminal, open a new one, and run ./start.sh again."
    exit 1
  fi
fi

say "Getting CCAT Prep ready (the first time this downloads Python 3.13 and takes a minute)..."
if ! uv sync --quiet; then
  say "CCAT Prep could not install its packages. Check your internet connection and run ./start.sh again."
  exit 1
fi

exec uv run --quiet python -m ccatprep
