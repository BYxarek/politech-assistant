#!/bin/sh
set -eu
umask 077

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
env_file=${POLITECH_ENV_FILE:-"$HOME/.config/politech-assistant/bot.env"}

if [ ! -r "$env_file" ]; then
    printf 'Missing configuration: %s\n' "$env_file" >&2
    exit 1
fi

set -a
. "$env_file"
set +a
: "${BOT_DATA_DIR:=$HOME/.local/state/politech-assistant}"
export BOT_DATA_DIR

cd "$project_dir"
exec .venv/bin/python -B -u main.py
