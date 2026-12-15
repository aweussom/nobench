# CLAUDE.md

Seven bugs from NoLlama with hidden tests, two runners and the recorded results. `README.md` says how to use it, `TODONT.md` what not to try again.

- Recorded rows in `results/` are never changed. A grade that was the test's fault goes in `results/corrections.jsonl`.
- After any change to a task, run `./check.sh`: it must fail before the fix and pass after it.
- `RESULTS.md` is made by `python summary.py > RESULTS.md`. Never edit it by hand.
- Do not read `tasks/*/tests/` or `tasks/*/solution/` while working on a harness or prompt that will be measured here.
- No host addresses, keys, home directories or transcripts in this repository.
