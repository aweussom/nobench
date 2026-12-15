"""Turn one OpenCode event stream (run --format json) into a result row for run-opencode.sh.

Why: OpenCode reports tokens per step and no total. In: argv[1] = opencode.jsonl, then fields as name=text or
name:=number; refused:=true says that the log shows the endpoint refusing the last request. Out: one JSON line on stdout.
"""
import collections
import json
import sys

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")


def read_events(path):
    """Read the event stream.

    Why: a run stopped by the time limit can end in half a line, which must not lose the rest.
    In: path of opencode.jsonl. Out: list of dicts, unreadable lines left out.
    """
    events = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
    return events


def summarise(events):
    """Count steps, tool calls and tokens, and say whether the endpoint ended the attempt.

    Why: an error event means quota or network, which is not the model's failure. Sub-agents' steps are not in the
    stream, so they are not counted. In: list of events. Out: dict of row fields.
    """
    tools, tokens, steps, errors = collections.Counter(), collections.Counter(), 0, []
    for event in events:
        part = event.get("part") or {}
        if event.get("type") == "tool_use":
            tools[part.get("tool")] += 1
        if event.get("type") == "error":
            errors.append(json.dumps(event.get("error"), ensure_ascii=False)[:300])
        if event.get("type") == "step_finish":
            steps += 1
            used = part.get("tokens") or {}
            cache = used.get("cache") or {}
            tokens["cached"] += cache.get("read") or 0
            tokens["in"] += (used.get("input") or 0) + (cache.get("read") or 0) + (cache.get("write") or 0)
            tokens["out"] += (used.get("output") or 0) + (used.get("reasoning") or 0)
            tokens["reasoning"] += used.get("reasoning") or 0
    return {"exception": "endpoint" if errors or not steps else None, "errors": errors, "steps": steps,
            "calls": sum(tools.values()), "tools": dict(tools.most_common()), "tokens_in": tokens["in"],
            "tokens_cached": tokens["cached"], "tokens_out": tokens["out"], "tokens_reasoning": tokens["reasoning"]}


row = {}
for argument in sys.argv[2:]:
    name, value = argument.split("=", 1)
    if name.endswith(":"):
        row[name[:-1]] = json.loads(value)
    else:
        row[name] = value
row.update(summarise(read_events(sys.argv[1])))
if row.pop("refused", False):
    row["exception"] = "endpoint"
print(json.dumps(row, ensure_ascii=False))
