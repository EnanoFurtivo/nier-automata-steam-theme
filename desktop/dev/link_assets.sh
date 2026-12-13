#!/bin/sh
# Local development: link the shared fonts and art into desktop/ and the theme folder into
# CSS Loader's themes directory. Safe to run again.
set -e
here=$(cd "$(dirname "$0")/.." && pwd)
repo=$(dirname "$here")
for name in fonts art; do
  src="$repo/shared/$name"
  [ -d "$src" ] || src="$repo/$name"
  [ -d "$src" ] || src="$repo/bigpicture/$name"
  ln -sfn "$src" "$here/$name"
done
mkdir -p "$HOME/homebrew/themes"
ln -sfn "$here" "$HOME/homebrew/themes/NieR-Automata Desktop"
echo "linked fonts, art and ~/homebrew/themes/NieR-Automata Desktop"
