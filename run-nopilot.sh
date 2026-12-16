#!/bin/bash
# Run nopilot (https://github.com/aweussom/nopilot) on the tasks. One JSON row per attempt is added to <out.jsonl>.
# Usage: [NOPILOT_PROFILE=ollama] [NOPILOT_MODEL=...] [NOPILOT_EFFORT=high] [LIMIT=900] run-nopilot.sh <out.jsonl> <attempts> [task...]
# The endpoint and key come from nopilot's own settings; no key is read here. There is no sandbox: the model runs
# commands as you. Run directories stay in ~/nobench-runs.
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${NOBENCH_DATA:-$HOME/.local/share/nobench}
NOPILOT_HOME=${NOPILOT_HOME:-$HOME/nopilot}
LIMIT=${LIMIT:-900}
out=$(realpath -m "$1"); attempts=$2; shift 2
if [ $# -eq 0 ]; then set -- $(ls "$HERE/tasks" | grep -v "^private-"); fi  # private tasks only when named
model=${NOPILOT_MODEL:-default}
rev=${NOPILOT_REV:-$(git -C "$NOPILOT_HOME" describe --always --dirty 2>/dev/null || echo unknown)}
work=$HOME/nobench-runs/nopilot-$(echo "$model" | tr ':/' '--')-$(date +%m%d-%H%M%S)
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
    (cd "$d/app" && timeout "$LIMIT" python3 "$NOPILOT_HOME/nopilot.py" -p < ../prompt.md > ../nopilot.out 2>&1); code=$?
    secs=$(( $(date +%s) - start ))
    state=$d/app/.nopilot/latest
    if [ ! -s "$state/meter.log" ]; then echo "$task-$n: no answer from the model, stopping: $(tail -n 1 "$d/nopilot.out")"; exit 3; fi
    steps=$(ls "$state/steps" | wc -l)
    tin=$(tail -n 1 "$state/meter.log" | grep -o 'session [0-9]* in' | grep -o '[0-9]*')
    tout=$(tail -n 1 "$state/meter.log" | grep -o '[0-9]* out' | grep -o '[0-9]*')
    # A run the endpoint ended (quota, network) is not the model's failure, so it stops the round instead of grinding on.
    exc=null
    if grep -E '^nopilot: (the endpoint answered|no answer from|the endpoint sent no)' "$d/nopilot.out" | grep -qv ', waiting [0-9]* s$'; then exc='"endpoint"'; fi
    reward=$("$HERE/grade.sh" "$task" "$d/app")
    parts=$(grep '^PARTS ' "$d/grade.out" | tail -n 1 | cut -c7-)  # how many of the bugs, for a task with several
    echo "{\"seat\": \"nopilot-$model\", \"version\": \"$rev\", \"effort\": \"${NOPILOT_EFFORT:-default}\", \"limit_s\": $LIMIT, \"task\": \"$task\", \"trial\": \"$task-$n\", \"reward\": $reward.0, \"parts\": ${parts:-null}, \"exception\": $exc, \"agent_s\": $secs, \"exit\": $code, \"steps\": $steps, \"tokens_in\": ${tin:-0}, \"tokens_out\": ${tout:-0}, \"started_at\": \"$(date -u -d @$start +%Y-%m-%dT%H:%M:%SZ)\"}" >> "$out"
    echo "$(date +%T) $task-$n reward=$reward seconds=$secs steps=$steps in=${tin:-0} out=${tout:-0}"
    if [ "$exc" != null ]; then echo "the endpoint ended $task-$n, stopping"; exit 3; fi
  done
done
echo "done, run directories in $work"
