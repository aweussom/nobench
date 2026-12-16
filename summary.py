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


def parts_of(name, rows, regraded):
    """Find the per-bug grades of one file's attempts.

    Why: rows from before 2026-12-16 have no "parts"; their kept trees were graded again into parts.jsonl, since
    recorded rows are never changed. In: file name, its rows, the rows of parts.jsonl.
    Out: list of parts dicts. Attempts ended by the endpoint are left out, as they say nothing about the model.
    """
    later = {r["trial"]: r["parts"] for r in regraded if r["file"] == name}
    found = [row.get("parts") or later.get(row["trial"]) for row in rows if not row.get("exception")]
    return [parts for parts in found if parts]


corrections = read_rows(RESULTS / "corrections.jsonl")
print("# Results\n")
print("Made by `summary.py` from `results/`. \"As graded\" is what the hidden test said on the day; \"corrected\" counts the")
print("attempts in `results/corrections.jsonl`, where the test was wrong. What the files are: see the README.\n")
print("| File | Seat | Attempts | Tasks | As graded | Corrected | Ended early | Minutes | Steps | Tokens in |")
print("|---|---|---|---|---|---|---|---|---|---|")
for path in sorted(RESULTS.glob("*.jsonl")):
    if path.name in ("corrections.jsonl", "parts.jsonl"):
        continue
    rows = read_rows(path)
    seats = ", ".join(sorted({row["seat"] for row in rows}))
    graded = sum(1 for row in rows if row["reward"])
    early = sum(1 for row in rows if row.get("exception"))
    steps, tokens = total(rows, "steps"), total(rows, "tokens_in", "input_tokens")
    print(f"| `{path.stem}` | {seats} | {len(rows)} | {len({row['task'].split('/')[-1] for row in rows})} | {graded} "
          f"| {corrected(path.name, rows, corrections)} | {early} | {total(rows, 'agent_s') / 60:.0f} "
          f"| {'' if steps is None else steps} | {'' if tokens is None else f'{tokens / 1e6:.1f}M'} |")

print("\n## `review-four-faults`, bug by bug\n")
print("Each bug is fixed (every check passes), partly fixed (some check that failed before now passes) or not.")
print("Attempts the endpoint ended are left out.\n")
print("| File | Attempts | Bugs fixed, per attempt | Fixed | Sharps | Muted chord | Swallowed section | Green check | Broke something |")
print("|---|---|---|---|---|---|---|---|---|")
regraded = read_rows(RESULTS / "parts.jsonl")
for path in sorted(RESULTS.glob("*.jsonl")):
    if path.name in ("corrections.jsonl", "parts.jsonl"):
        continue
    parts = parts_of(path.name, read_rows(path), regraded)
    if not parts:
        continue
    cells = []
    for bug in ("sharps", "muted", "break", "parity"):
        words = [p[bug] for p in parts]
        cells.append(f"{words.count('fixed')}" + (f" + {words.count('partly')} partly" if "partly" in words else ""))
    print(f"| `{path.stem}` | {len(parts)} | {', '.join(str(p['fixed']) for p in parts)} "
          f"| {sum(p['fixed'] for p in parts)} of {sum(p['of'] for p in parts)} | {' | '.join(cells)} "
          f"| {sum(1 for p in parts if p['broke'])} |")
