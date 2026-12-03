#!/usr/bin/env bash
# Adds the zsh integration to ~/.zshrc (once).
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ZSHRC=${ZSHRC:-${ZDOTDIR:-$HOME}/.zshrc}
LINE="source \"$ROOT/shell/asst.zsh\""

if grep -qF "shell/asst.zsh" "$ZSHRC" 2>/dev/null; then
    sed -i "\|shell/asst.zsh|c\\$LINE" "$ZSHRC"    # update path if the repo moved
    echo "Updated entry in $ZSHRC"
else
    printf '\n# Bash Assistant\n%s\n' "$LINE" >> "$ZSHRC"
    echo "Added entry to $ZSHRC"
fi
echo "Done. Open a new terminal or run: source $ZSHRC"
