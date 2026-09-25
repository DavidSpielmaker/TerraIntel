#!/bin/bash
# TerraIntel wrapper script
# This ensures the virtual environment is always used

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
source "$SCRIPT_DIR/.venv/bin/activate"
exec terraintel "$@"
