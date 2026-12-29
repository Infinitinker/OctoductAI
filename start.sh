#!/bin/sh
# Starts switcherooai from this checkout, with its own settings in ~/.config/SwitcherooAI Dev, never the
# installed app's.
# -P: without it, Python would look for the app's modules in the current folder first.
# Set up the .venv first, as docs/development.md says.
exec "$(dirname "$(readlink -f "$0")")/.venv/bin/python" -P -m switcherooai "$@"
