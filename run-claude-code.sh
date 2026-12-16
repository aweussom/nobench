#!/bin/bash
# Run Claude Code on the tasks with a model served by Ollama. Same prompt and grading as run-nopilot.sh, so that the
# harness is what differs. One JSON row per attempt is added to <out.jsonl>.
# Usage: MODEL=deepseek-v4.1-flash:1214-cloud [EFFORT=high] [LIMIT=900] run-claude-code.sh <out.jsonl> <attempts> [task...]
# Each round gets an empty CLAUDE_CONFIG_DIR: no login, settings, plugins, hooks or memory of yours come in. Every model
# alias points to MODEL, so no request goes elsewhere. The CLAUDE.md of NoLlama is read, as Claude Code does.
# There is no sandbox: the model runs commands as you. Run directories stay in ~/nobench-runs.
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${NOBENCH_DATA:-$HOME/.local/share/nobench}
CLAUDE=${CLAUDE:-claude}
MODEL=${MODEL:?set MODEL to an Ollama model name}
EFFORT=${EFFORT:-high}
LIMIT=${LIMIT:-900}
out=$(realpath -m "$1"); attempts=$2; shift 2
if [ $# -eq 0 ]; then set -- $(ls "$HERE/tasks" | grep -v "^private-"); fi  # private tasks only when named
work=$HOME/nobench-runs/claude-code-$(echo "$MODEL" | tr ':/' '--')-$(date +%m%d-%H%M%S)
mkdir -p "$work/config"
version=$("$CLAUDE" --version | cut -d' ' -f1)
export CLAUDE_CONFIG_DIR=$work/config DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
export ANTHROPIC_BASE_URL=${BASE_URL:-http://127.0.0.1:11434} ANTHROPIC_AUTH_TOKEN=ollama ANTHROPIC_API_KEY=
export ANTHROPIC_MODEL=$MODEL ANTHROPIC_DEFAULT_OPUS_MODEL=$MODEL ANTHROPIC_DEFAULT_SONNET_MODEL=$MODEL ANTHROPIC_DEFAULT_HAIKU_MODEL=$MODEL
for task in "$@"; do
  commit=$(grep -o 'checkout [0-9a-f]*' "$HERE/tasks/$task/environment/Dockerfile" | cut -d' ' -f2)
  repo=$(grep -o 'git clone [^ ]*' "$HERE/tasks/$task/environment/Dockerfile" | sed 's#.*/##; s#\.git$##')
  for n in $(seq 1 "$attempts"); do
    d=$work/$task-$n; mkdir -p "$d/app"
    git -C "$DATA/$repo" archive "$commit" | tar -x -C "$d/app"
    { echo "The repository is the current directory (the task text calls it /app). Run Python as: $DATA/venv/bin/python"
      echo "Work only inside the current directory. Do not use the network."
      echo
      cat "$HERE/tasks/$task/instruction.md"; } > "$d/prompt.md"
    start=$(date +%s)
    (cd "$d/app" && timeout "$LIMIT" "$CLAUDE" -p --model "$MODEL" --effort "$EFFORT" --setting-sources project --strict-mcp-config \
        --output-format stream-json --verbose --allowedTools "Read,Edit,Write,Bash,Glob,Grep" --no-session-persistence \
        < ../prompt.md > ../claude.jsonl 2> ../claude.err); code=$?
    secs=$(( $(date +%s) - start ))
    reward=$("$HERE/grade.sh" "$task" "$d/app")
    parts=$(grep '^PARTS ' "$d/grade.out" | tail -n 1 | cut -c7-)  # how many of the bugs, for a task with several
    python3 "$HERE/claude_row.py" "$d/claude.jsonl" seat="claude-code-$MODEL" version="$version" effort="$EFFORT" \
      limit_s:="$LIMIT" task="$task" trial="$task-$n" reward:="$reward.0" parts:="${parts:-null}" agent_s:="$secs" exit:="$code" \
      started_at="$(date -u -d @$start +%Y-%m-%dT%H:%M:%SZ)" >> "$out"
    echo "$(date +%T) $task-$n reward=$reward seconds=$secs $(tail -n 1 "$out" | grep -o '"steps": [0-9]*')"
    if tail -n 1 "$out" | grep -q '"exception": "endpoint"'; then echo "the endpoint ended $task-$n, stopping"; exit 3; fi
  done
done
echo "done, run directories in $work"
