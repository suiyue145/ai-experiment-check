#!/bin/bash
# ai-experiment-check - installer
# Double-click to run, or: bash install.command
#
# Installs to:      ~/Documents/ai-experiment-check
# Command created:  ~/.local/bin/check-result
# No sudo. No network. Nothing written outside those paths (and ~/.zshrc, only if you say yes).
set -u

SRC="$(cd "$(dirname "$0")" && pwd)"
APP_HOME="${EXPCHECK_HOME:-$HOME/Documents/ai-experiment-check}"
BIN_DIR="${EXPCHECK_BIN:-$HOME/.local/bin}"
MARKER=".installed-by-expcheck"
ZRC="$HOME/.zshrc"
BEGIN_MARK="# >>> ai-experiment-check >>>"
END_MARK="# <<< ai-experiment-check <<<"

say() { printf '%s\n' "$*"; }

pause_and_exit() {
  local code="$1"
  if [ "${EXPCHECK_NO_PAUSE:-0}" != "1" ]; then
    printf '\nPress Enter to close...'
    read -r _ || true
  fi
  exit "$code"
}

fail() { printf '\nError: %s\n' "$*" >&2; pause_and_exit 1; }

say "ai-experiment-check 1.0"
say "========================================"
say "Offline checklist plus a data self-check script."
say ""

# ---------- 1. python3 ----------
# A path containing a quote or newline would corrupt the wrapper written below.
case "$APP_HOME" in
  *'"'*|*"'"*|*$'\n'*)
    fail "install path contains a quote or newline: $APP_HOME. Choose a plain path."
    ;;
esac

if ! command -v python3 >/dev/null 2>&1; then
  fail "python3 not found. Run 'xcode-select --install', or install Python 3, then retry."
fi
PY_VERSION="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo unknown)"
say "[1/5] python3 $PY_VERSION found. Standard library only, no pip required."

# ---------- 2. refuse to clobber an unrelated directory ----------
if [ -e "$APP_HOME" ]; then
  if [ ! -f "$APP_HOME/$MARKER" ]; then
    fail "$APP_HOME already exists and was not created by this installer.
       Move it away first, or set EXPCHECK_HOME to a different path."
  fi
fi
mkdir -p "$APP_HOME" "$BIN_DIR" 2>/dev/null || fail "cannot create $APP_HOME or $BIN_DIR"

cp "$SRC/experiment-checklist.html" "$APP_HOME/" || fail "failed to copy the checklist"
cp "$SRC/check_result.py" "$APP_HOME/" || fail "failed to copy the script"
if [ -f "$SRC/README.md" ]; then cp "$SRC/README.md" "$APP_HOME/" 2>/dev/null || true; fi
chmod +x "$APP_HOME/check_result.py" 2>/dev/null || true
printf 'installed %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" > "$APP_HOME/$MARKER"
say "[2/5] Files installed in $APP_HOME"

# ---------- 3. command wrapper ----------
cat > "$BIN_DIR/check-result" <<EOF
#!/bin/sh
exec python3 "$APP_HOME/check_result.py" "\$@"
EOF
chmod +x "$BIN_DIR/check-result" || fail "cannot make $BIN_DIR/check-result executable"
say "[3/5] Command created: $BIN_DIR/check-result"

# ---------- 4. PATH ----------
case ":$PATH:" in
  *":$BIN_DIR:"*)
    say "[4/5] $BIN_DIR is already on PATH, use check-result directly"
    ;;
  *)
    if grep -qF "$BEGIN_MARK" "$ZRC" 2>/dev/null; then
      say "[4/5] PATH block already present in $ZRC"
    elif [ "${EXPCHECK_NO_PAUSE:-0}" = "1" ]; then
      say "[4/5] $BIN_DIR is not on PATH (test mode, skipping the prompt)"
    else
      say "[4/5] $BIN_DIR is not on PATH"
      printf '      Add it to ~/.zshrc? [y/N] '
      read -r answer || answer="N"
      case "${answer:-N}" in
        y|Y)
          {
            printf '\n%s\n' "$BEGIN_MARK"
            printf 'export PATH="%s:$PATH"\n' "$BIN_DIR"
            printf '%s\n' "$END_MARK"
          } >> "$ZRC"
          say "      Added to ~/.zshrc. Open a new terminal, or run: source ~/.zshrc"
          ;;
        *)
          say "      Skipped. Use the full path instead: $BIN_DIR/check-result"
          ;;
      esac
    fi
    ;;
esac

# ---------- 5. self-test ----------
if python3 "$APP_HOME/check_result.py" --version >/dev/null 2>&1; then
  say "[5/5] Self-test passed: the script runs"
else
  fail "self-test failed: $APP_HOME/check_result.py did not run"
fi

if [ "${EXPCHECK_NO_OPEN:-0}" != "1" ]; then
  open "$APP_HOME/experiment-checklist.html" >/dev/null 2>&1 || true
fi

say ""
say "Done."
say "----------------------------------------"
say "Checklist  $APP_HOME/experiment-checklist.html"
say "Script     check-result data.csv --expect-rows 12000 --key id --split split"
say "Uninstall  run uninstall.command from the same folder"
pause_and_exit 0
