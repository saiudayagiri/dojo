#!/bin/sh
# Install dojo for the current user. Nothing here needs sudo.
#   ./install.sh          link the `dojo` command into ~/.local/bin
#   ./install.sh --hook   also add the shell hook to your ~/.zshrc or ~/.bashrc
set -eu

here=$(cd "$(dirname "$0")" && pwd)
bin_dir="${DOJO_BIN_DIR:-$HOME/.local/bin}"

command -v git >/dev/null 2>&1 || { echo "dojo needs git, which was not found." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "dojo needs python3 (3.8 or newer), which was not found." >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' \
  || { echo "dojo needs Python 3.8 or newer." >&2; exit 1; }

mkdir -p "$bin_dir"
ln -sf "$here/bin/dojo" "$bin_dir/dojo"
echo "Installed: $bin_dir/dojo"

case ":$PATH:" in
  *":$bin_dir:"*) ;;
  *) echo "Note: $bin_dir is not on your PATH. Add this to your shell startup file:"
     echo "  export PATH=\"$bin_dir:\$PATH\"" ;;
esac

case "${SHELL:-}" in
  */zsh) shell=zsh; rc="$HOME/.zshrc" ;;
  */bash) shell=bash; rc="$HOME/.bashrc" ;;
  *) shell=""; rc="" ;;
esac

if [ -z "$shell" ]; then
  echo "Your shell is not zsh or bash, so there is no hook for it yet."
  echo "You can still run \`dojo status\` and \`dojo explain\` by hand."
  exit 0
fi

line="eval \"\$(dojo init $shell)\""
if [ "${1:-}" = "--hook" ]; then
  if [ -f "$rc" ] && grep -qF "dojo init $shell" "$rc"; then
    echo "The hook is already in $rc."
  else
    printf '\n# dojo: git tips after each command\n%s\n' "$line" >> "$rc"
    echo "Added the hook to $rc. Open a new terminal to start."
  fi
else
  echo "To get tips after each command, add this line to $rc (or run ./install.sh --hook):"
  echo "  $line"
fi
