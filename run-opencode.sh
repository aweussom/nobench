#!/bin/bash
# Run OpenCode on the tasks. Same prompt and grading as the other two runners, so that the harness is what differs.
# One JSON row per attempt is added to <out.jsonl>.
# Usage: MODEL=opencode/deepseek-v4.1-flash-free [VARIANT=high] [LIMIT=900] run-opencode.sh <out.jsonl> <attempts> [task...]
# Every attempt gets empty config and data directories: no login, settings or sessions of yours come in, so this is for
# models that need no key. hide.sh keeps the answers out of sight; the model still runs commands as you. Run directories
# stay in ~/nobench-runs.
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${NOBENCH_DATA:-$HOME/.local/share/nobench}
OPENCODE=$(command -v "${OPENCODE:-opencode}")
# The Windows program is found on WSL's PATH too. It starts in the directory Windows was in, not in the attempt's.
case $(readlink -f "$OPENCODE") in ""|/mnt/?/*) echo "set OPENCODE to a Linux build of OpenCode (found: ${OPENCODE:-none})"; exit 2;; esac
MODEL=${MODEL:?set MODEL to provider/model}
LIMIT=${LIMIT:-900}
out=$(realpath -m "$1"); attempts=$2; shift 2
if [ $# -eq 0 ]; then set -- $(ls "$HERE/tasks" | grep -v "^private-"); fi  # private tasks only when named
work=$HOME/nobench-runs/opencode-$(echo "$MODEL" | tr ':/' '--')-$(date +%m%d-%H%M%S)
version=$("$OPENCODE" --version)
export OPENCODE_DISABLE_AUTOUPDATE=1 OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1 OPENCODE_DISABLE_CLAUDE_CODE_SKILLS=1
variant=(); if [ -n "$VARIANT" ]; then variant=(--variant "$VARIANT"); fi
for task in "$@"; do
  commit=$(grep -o 'checkout [0-9a-f]*' "$HERE/tasks/$task/environment/Dockerfile" | cut -d' ' -f2)
  repo=$(grep -o 'git clone [^ ]*' "$HERE/tasks/$task/environment/Dockerfile" | sed 's#.*/##; s#\.git$##')
  for n in $(seq 1 "$attempts"); do
    d=$work/$task-$n; mkdir -p "$d/app" "$d/config" "$d/data" "$d/state" "$d/cache"
    # OpenCode's list of models and its helper programs. With an empty cache the first request failed (2026-12-16).
    cp -r "$HOME/.cache/opencode" "$d/cache/" 2>/dev/null
    git -C "$DATA/$repo" archive "$commit" | tar -x -C "$d/app"
    { echo "The repository is the current directory (the task text calls it /app). Run Python as: $DATA/venv/bin/python"
      echo "Work only inside the current directory. Do not use the network."
      echo
      cat "$HERE/tasks/$task/instruction.md"; } > "$d/prompt.md"
    start=$(date +%s)
    (cd "$d/app" && XDG_CONFIG_HOME=$d/config XDG_DATA_HOME=$d/data XDG_STATE_HOME=$d/state XDG_CACHE_HOME=$d/cache timeout "$LIMIT" "$HERE/hide.sh" "$d" "$OPENCODE" run \
        -m "$MODEL" "${variant[@]}" --format json --thinking --dangerously-skip-permissions -- "$(cat ../prompt.md)" \
        < /dev/null > ../opencode.jsonl 2> ../opencode.err); code=$?
    secs=$(( $(date +%s) - start ))
    reward=$("$HERE/grade.sh" "$task" "$d/app")
    parts=$(grep '^PARTS ' "$d/grade.out" | tail -n 1 | cut -c7-)  # how many of the bugs, for a task with several
    # OpenCode waits and tries again when the endpoint refuses it, and says so only in its log.
    refused=false
    if [ "$code" != 0 ] && grep -hE 'message=stream |message="stream error"' "$d"/data/opencode/log/*.log | grep -v small=true | tail -n 1 | grep -q 'stream error'; then refused=true; fi
    python3 "$HERE/opencode_row.py" "$d/opencode.jsonl" refused:="$refused" seat="opencode-$MODEL" version="$version" effort="${VARIANT:-default}" \
      limit_s:="$LIMIT" task="$task" trial="$task-$n" reward:="$reward.0" parts:="${parts:-null}" agent_s:="$secs" exit:="$code" \
      started_at="$(date -u -d @$start +%Y-%m-%dT%H:%M:%SZ)" >> "$out"
    echo "$(date +%T) $task-$n reward=$reward seconds=$secs $(tail -n 1 "$out" | grep -o '"steps": [0-9]*')"
    if tail -n 1 "$out" | grep -q '"exception": "endpoint"'; then echo "the endpoint ended $task-$n, stopping"; exit 3; fi
  done
done
echo "done, run directories in $work"
