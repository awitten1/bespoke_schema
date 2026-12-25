#!/usr/bin/env bash
# Lets Claude Code design the schema, then measures the design. See docs/claude-code-designer.md.
#
#   scripts/designer/run.sh CONFIG NAME [MODEL]
#
# Claude Code runs in a new, empty folder. It can read and write files there and run two commands,
# `ask` and `practice`. It cannot read this repository, the data, earlier runs or your home folder,
# because they hold the hidden parameter values and earlier designs.
set -euo pipefail

config="$(realpath "$1")"
name="$2"
model="${3:-claude-sonnet-5-6}"
repository="$(cd "$(dirname "$0")/../.." && pwd -P)"
folder="${DESIGNER_FOLDER:-/var/tmp/designer}/$name"

hidden=("$HOME" "$repository" "$(realpath "$repository/data")" "$(realpath "$repository/runs")")
mkdir -p "$folder/.claude"
folder="$(cd "$folder" && pwd -P)"
for path in "${hidden[@]}"; do
    if [[ "$folder/" == "$path/"* ]]; then
        echo "$folder is inside $path, which the designer must not read. Set DESIGNER_FOLDER." >&2
        exit 1
    fi
done
if [[ -n "$(ls "$folder")" ]]; then echo "$folder is not empty. Choose another name." >&2; exit 1; fi

{
    echo '{ "permissions": { "deny": ['
    for path in "${hidden[@]}"; do echo "  \"Read(/$path/**)\", \"Edit(/$path/**)\","; done
    echo '  "WebFetch", "WebSearch", "Agent"'
    echo '] } }'
} >"$folder/.claude/settings.json"

# Bill the subscription that Claude Code is signed in with, never an API key.
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
export BESPOKE_CONFIG="$config"
export PATH="$repository/scripts/designer:$PATH"

cd "$repository"
uv run -q bespoke-schema --config "$config" brief >"$folder/BRIEF.md"

echo "Designing in $folder with $model, started $(date)"
cd "$folder"
claude -p "Read BRIEF.md in this folder and do the task it describes." --model "$model" \
    --permission-mode dontAsk \
    --allowedTools "Bash(ask:*)" "Bash(practice:*)" Read Write Edit Glob Grep \
    --output-format stream-json --verbose >session.jsonl 2>claude_errors.log || true
echo "Designing ended $(date)"
if [[ ! -s design.json ]]; then echo "No design.json was written. See $folder" >&2; exit 1; fi

cd "$repository"
uv run bespoke-schema --config "$config" score "$folder/design.json" --name "$name"
echo "The designer's files, including its session log, are in $folder"
