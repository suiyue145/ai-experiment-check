#!/bin/bash
# ai-experiment-check - uninstaller
#
# Removes the installed files, the check-result command, and the PATH block
# this installer added to ~/.zshrc. Refuses to delete anything it cannot
# positively identify as its own. Your data files are never touched.
set -u

APP_HOME="${EXPCHECK_HOME:-$HOME/Documents/ai-experiment-check}"
BIN_DIR="${EXPCHECK_BIN:-$HOME/.local/bin}"
MARKER=".installed-by-expcheck"
ZRC="$HOME/.zshrc"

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

# ---------- safety guards ----------
# Never delete a path that is empty, shallow, the home directory, or the root.
case "$APP_HOME" in
  ""|"/"|"$HOME"|"$HOME/"|"$HOME/.")
    fail "refusing to delete '$APP_HOME'. Point EXPCHECK_HOME at the install directory."
    ;;
esac
if [ -d "$APP_HOME" ] && [ ! -f "$APP_HOME/$MARKER" ]; then
  fail "$APP_HOME exists but has no $MARKER, so it was not installed here.
       Refusing to delete it. Remove it manually if you are certain."
fi

say "ai-experiment-check 1.0 - uninstall"
say "========================================"
say "Will remove:"
say "  directory  $APP_HOME"
say "  command    $BIN_DIR/check-result"
say "  PATH block in ~/.zshrc, if present"
say ""
if [ "${EXPCHECK_NO_PAUSE:-0}" != "1" ]; then
  printf 'Proceed? [y/N] '
  read -r ok || ok="N"
  case "${ok:-N}" in y|Y) ;; *) say "Cancelled."; pause_and_exit 0;; esac
fi

if [ -d "$APP_HOME" ]; then
  rm -rf -- "$APP_HOME" && say "Removed $APP_HOME" || say "Could not remove $APP_HOME, delete it manually"
fi

if [ -f "$BIN_DIR/check-result" ]; then
  rm -f -- "$BIN_DIR/check-result" && say "Removed the check-result command" || say "Could not remove the command"
fi

if [ -f "$ZRC" ]; then
  python3 - "$ZRC" <<'PY' || say "Could not edit ~/.zshrc; remove the marked block by hand"
import io, sys
path = sys.argv[1]
begin = "# >>> ai-experiment-check >>>"
end = "# <<< ai-experiment-check <<<"
lines = io.open(path, encoding="utf-8").read().splitlines(True)
kept, skipping = [], False
for line in lines:
    stripped = line.strip()
    if stripped == begin:
        skipping = True
        continue
    if stripped == end:
        skipping = False
        continue
    if not skipping:
        kept.append(line)
if len(kept) != len(lines):
    io.open(path, "w", encoding="utf-8").writelines(kept)
    print("Cleaned the PATH block from ~/.zshrc")
else:
    print("Nothing to clean in ~/.zshrc")
PY
fi

say ""
say "Uninstalled. Your own CSV files were not touched."
pause_and_exit 0
