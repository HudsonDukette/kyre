#!/usr/bin/env sh
# Put the kyre command (and the old duk name) on your PATH.
#   ./install.sh              installs into ~/.local/bin
#   ./install.sh /usr/local/bin
set -e
here=$(cd "$(dirname "$0")" && pwd)
target=${1:-$HOME/.local/bin}
mkdir -p "$target"
ln -sf "$here/kyre" "$target/kyre"
ln -sf "$here/duk" "$target/duk"
echo "kyre -> $target/kyre"
echo "duk  -> $target/duk  (old short name, same compiler)"
case ":$PATH:" in
  *":$target:"*) ;;
  *) echo "now add this to your shell profile: export PATH=\"$target:\$PATH\"" ;;
esac
