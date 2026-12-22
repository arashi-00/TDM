#!/usr/bin/env bash
# TDM installer for Linux. No root needed.
set -euo pipefail

REPO=${TDM_REPO:-"https://github.com/tdm-project/tdm.git"}
BIN_DIR="$HOME/.local/bin"
PY="${PYTHON:-python3}"

say() { printf '\033[1;36m[TDM]\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[TDM] error:\033[0m %s\n' "$*" >&2; exit 1; }

command -v "$PY" >/dev/null 2>&1 || die "python3 not found. Install python3 first."
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)' \
  || die "Python 3.9+ required."

mkdir -p "$BIN_DIR"

# --- Prefer pipx when available --------------------------------------------
if command -v pipx >/dev/null 2>&1; then
  say "Installing TDM with pipx..."
  if [ -d "$PWD/.git" ] || [ -f "$PWD/pyproject.toml" ]; then
    pipx install --force --editable "$PWD" 2>/dev/null || pipx install --force "$PWD"
  else
    pipx install --force git+"$REPO"
  fi
  pipx inject tdm yt-dlp yt-dlp-ejs >/dev/null 2>&1 || true
else
  say "pipx not found — installing pipx..."
  "$PY" -m pip install --user pipx >/dev/null 2>&1 || die "Could not install pipx"
  "$PY" -m pipx ensurepath >/dev/null 2>&1 || true
  export PATH="$BIN_DIR:$PATH"
  if [ -f "$PWD/pyproject.toml" ]; then
    pipx install --force "$PWD"
  else
    pipx install --force git+"$REPO"
  fi
  pipx inject tdm yt-dlp yt-dlp-ejs >/dev/null 2>&1 || true
fi

say "Ensuring yt-dlp is current..."
pipx runpip tdm install -U yt-dlp >/dev/null 2>&1 || \
  "$PY" -m pip install --user -U yt-dlp >/dev/null 2>&1 || true

# --- Make sure ~/.local/bin is on PATH -------------------------------------
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) printf '\n# TDM\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME/.bashrc"
     [ -f "$HOME/.zshrc" ] && printf '\n# TDM\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME/.zshrc"
     say "Added $BIN_DIR to ~/.bashrc — restart your shell or: source ~/.bashrc" ;;
esac

say "Done. Run: tdm URL1 URL2"
