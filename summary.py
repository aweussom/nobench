"""Print the result tables from results/*.jsonl as Markdown.

Why: figures copied by hand drift. Usage: python summary.py > RESULTS.md
"""
import json
import pathlib
import sys

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace", newline="\n")

RESULTS = pathlib.Path(__file__).resolve().parent / "results"


def read_rows(path):
    """Read one result file.

    Why: every file is one JSON object per line. In: path. Out: list of dicts.
    """
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def total(rows, *names):
    """Add up one figure over the rows.

    Why: the harnesses name the same figure differently, and some do not report it; a partial sum would mislead.
    In: rows and the possible field names. Out: the sum, or None when any row lacks it.
    """
    values = [next((row[name] for name in names if row.get(name) is not None), None) for row in rows]
    if None in values:
        return None
    return sum(values)


def corrected(name, rows, corrections):
    """Count passes with the corrected tests.

    Why: recorded rows are never changed; corrections.jsonl says which grades were the test's fault.
    In: file name, its rows, the corrections. Out: number of passes.
    """
    passed = 0
    for row in rows:
        reward = row["reward"] or 0
        for c in corrections:
            if c["file"] == name and c["trial"] == row["trial"] and c["arm"] == row.get("arm"):
                reward = c["corrected"]
        passed += 1 if reward else 0
    return passed


corrections = read_rows(RESULTS / "corrections.jsonl")
print("# Results\n")
print("Made by `summary.py` from `results/`. \"As graded\" is what the hidden test said on the day; \"corrected\" counts the")
print("attempts in `results/corrections.jsonl`, where the test was wrong. What the files are: see the README.\n")
print("| File | Seat | Attempts | Tasks | As graded | Corrected | Ended early | Minutes | Steps | Tokens in |")
print("|---|---|---|---|---|---|---|---|---|---|")
for path in sorted(RESULTS.glob("*.jsonl")):
    if path.name == "corrections.jsonl":
        continue
    rows = read_rows(path)
    seats = ", ".join(sorted({row["seat"] for row in rows}))
    graded = sum(1 for row in rows if row["reward"])
    early = sum(1 for row in rows if row.get("exception"))
    steps, tokens = total(rows, "steps"), total(rows, "tokens_in", "input_tokens")
    print(f"| `{path.stem}` | {seats} | {len(rows)} | {len({row['task'].split('/')[-1] for row in rows})} | {graded} "
          f"| {corrected(path.name, rows, corrections)} | {early} | {total(rows, 'agent_s') / 60:.0f} "
          f"| {'' if steps is None else steps} | {'' if tokens is None else f'{tokens / 1e6:.1f}M'} |")
