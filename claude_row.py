"""Turn one Claude Code event stream (--output-format stream-json) into a result row for run-claude-code.sh.

Why: the stream holds one event per content block, so counting lines counts an answer several times; answers are told
apart by message id. In: argv[1] = claude.jsonl, then fields as name=text or name:=number. Out: one JSON line on stdout.
"""
import collections
import json
import sys

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")


def read_events(path):
    """Read the event stream.

    Why: a run stopped by the time limit can end in half a line, which must not lose the rest.
    In: path of claude.jsonl. Out: list of dicts, unreadable lines left out.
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
    """Count answers, tool calls and tokens, and say whether the endpoint ended the attempt.

    Why: the final result event is missing when the limit stops the run, so tokens fall back to the answers' own usage.
    In: list of events. Out: dict of row fields.
    """
    answers, tools, models = {}, collections.Counter(), set()
    result = {}
    for event in events:
        if event.get("type") == "result":
            result = event
        if event.get("type") != "assistant":
            continue
        message = event["message"]
        answers[message.get("id")] = message.get("usage") or {}
        models.add(message.get("model"))
        for block in message.get("content") or []:
            if block.get("type") == "tool_use":
                tools[block.get("name")] += 1
    per_model = list((result.get("modelUsage") or {}).values())
    if per_model:
        tokens_in = sum(u.get("inputTokens", 0) + u.get("cacheReadInputTokens", 0) + u.get("cacheCreationInputTokens", 0) for u in per_model)
        cached = sum(u.get("cacheReadInputTokens", 0) for u in per_model)
        tokens_out = sum(u.get("outputTokens", 0) for u in per_model)
    else:
        usage = list(answers.values())
        cached = sum(u.get("cache_read_input_tokens") or 0 for u in usage)
        tokens_in = cached + sum((u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0) for u in usage)
        tokens_out = sum(u.get("output_tokens") or 0 for u in usage)
    failed = bool(result.get("is_error")) and result.get("subtype") == "success"
    return {"exception": "endpoint" if failed or not answers else None, "steps": len(answers), "calls": sum(tools.values()),
            "tools": dict(tools.most_common()), "tokens_in": tokens_in, "tokens_cached": cached, "tokens_out": tokens_out,
            "models": sorted(m for m in models if m), "denials": len(result.get("permission_denials") or [])}


row = {}
for argument in sys.argv[2:]:
    name, value = argument.split("=", 1)
    if name.endswith(":"):
        row[name[:-1]] = json.loads(value)
    else:
        row[name] = value
row.update(summarise(read_events(sys.argv[1])))
print(json.dumps(row, ensure_ascii=False))
