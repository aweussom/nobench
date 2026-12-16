#!/bin/bash
# Check the bench itself, no model needed: every task must fail on the code before the fix and pass with the owner's fix.
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${NOBENCH_DATA:-$HOME/.local/share/nobench}
work=$(mktemp -d); bad=0
for dir in "$HERE"/tasks/*/; do
  task=$(basename "$dir")
  commit=$(grep -o 'checkout [0-9a-f]*' "$dir/environment/Dockerfile" | cut -d' ' -f2)
  repo=$(grep -o 'git clone [^ ]*' "$dir/environment/Dockerfile" | sed 's#.*/##; s#\.git$##')
  mkdir -p "$work/$task/app"
  git -C "$DATA/$repo" archive "$commit" | tar -x -C "$work/$task/app"
  before=$("$HERE/grade.sh" "$task" "$work/$task/app")
  parts_before=$(grep '^PARTS ' "$work/$task/grade.out")
  sed "s#^cd /app#cd $work/$task/app#" "$dir/solution/solve.sh" | bash > "$work/$task/solve.out" 2>&1
  after=$("$HERE/grade.sh" "$task" "$work/$task/app")
  verdict=ok; if [ "$before" != 0 ] || [ "$after" != 1 ]; then verdict=WRONG; bad=1; fi
  # A task that is graded per bug must count none before the fix and all after it, with nothing half done or broken.
  if grep -q 'print("PARTS ' "$dir"/tests/test_*.py; then
    if ! echo "$parts_before" | grep -q '"fixed": 0,.*"broke": \[\]' || echo "$parts_before" | grep -q partly; then verdict=WRONG; bad=1; fi
    if ! grep '^PARTS ' "$work/$task/grade.out" | grep -q '"fixed": \([0-9]*\), "of": \1,.*"broke": \[\]'; then verdict=WRONG; bad=1; fi
  fi
  echo "$task before=$before after=$after $verdict"
done
echo "trees in $work"
exit $bad
