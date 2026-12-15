#!/bin/bash
# Grade one tree: copy the task's hidden test over it and run it. Prints 1 (passed) or 0.
# Usage: grade.sh <task> <tree>; the test's output goes to <tree>/../grade.out
# 4 GB of address space: one model's fix once grew to 7.2 GB in 78 s and took the round down. Hitting the cap is a fail.
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${NOBENCH_DATA:-$HOME/.local/share/nobench}/venv/bin/python
tests=$HERE/tasks/$1/tests
hidden=$(ls "$tests" | grep '^test_.*\.py$')
cp "$tests/$hidden" "$2/tests/$hidden"
if (cd "$2" && ulimit -v 4194304 && timeout 240 "$PY" "tests/$hidden" > ../grade.out 2>&1); then echo 1; else echo 0; fi
