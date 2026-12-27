#!/bin/sh
# Install or update TerraIntel in its data folder, outside this source folder.
# macOS does not let scheduled jobs read ~/Documents, so they need their own copy.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
if [ "$(uname)" = Darwin ]; then
    default="$HOME/Library/Application Support/TerraIntel"
else
    default="${XDG_DATA_HOME:-$HOME/.local/share}/terraintel"
fi
home=${TERRAINTEL_HOME:-$default}
app="$home/app"

python=${PYTHON:-}
if [ -z "$python" ]; then
    for candidate in python3.13 python3.12 python3.11 python3; do
        if command -v "$candidate" >/dev/null 2>&1; then python=$candidate; break; fi
    done
fi
if ! "${python:-false}" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    echo "TerraIntel needs Python 3.11 or newer." >&2
    exit 1
fi

mkdir -p "$home"
chmod 700 "$home"
[ -x "$app/bin/python" ] || "$python" -m venv "$app"
echo "Installing into $app"
"$app/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade "$here"
# The version number may not have changed, so make sure the code itself is replaced.
"$app/bin/python" -m pip install --quiet --disable-pip-version-check --force-reinstall --no-deps "$here"

bin="$HOME/.local/bin"
mkdir -p "$bin"
ln -sf "$app/bin/terraintel" "$bin/terraintel"
echo "Installed $("$app/bin/terraintel" --version)"
case ":$PATH:" in
    *":$bin:"*) echo "Try: terraintel status" ;;
    *) echo "Add $bin to your PATH, or run: $bin/terraintel status" ;;
esac
