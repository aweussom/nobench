# nobench

Seven bugs I had, as a benchmark. It covers one project and says little about which model is best in general. I use it to choose for my own code.

The bugs come from [NoLlama](https://github.com/aweussom/NoLlama), my server for running models on Intel hardware. Each task gives a model the code as it was right before the bug was fixed, and a description of the problem. A test the model is not shown decides whether it worked. I use them to see what a model does in [nopilot](https://github.com/aweussom/nopilot), my own harness with one tool, next to what the same model does in a full one.

## The tasks

| Task | What is wrong | What the model is told |
|---|---|---|
| `cancel-reaches-next-request` | Closing a finished request stops the next one | the order of events, and what must hold afterwards |
| `raw-zero-token-cancelled` | The same bug | the user's report and log |
| `keepalive-held-tool-call` | Nothing is sent during a long tool call, so the client gives up and asks again | the mechanism, and what to send |
| `raw-client-gone-loop` | The same bug | the user's report and log ([issue 51](https://github.com/aweussom/NoLlama/issues/51), with a user name taken out of a path) |
| `failed-reload-sticks-loading` | One failed reload leaves the device "loading" for ever | the mechanism, and what must hold afterwards |
| `raw-reload-503` | The same bug | what was observed |
| `npu-hint-on-gpu-slot` | A GPU error gets advice meant for the NPU | the mechanism |

So it is four bugs, three of them asked about in two ways. No model or Intel device is needed; the tests use fakes.

## Try it

Linux or WSL, Python 3.12. The first command fetches NoLlama and the Python packages its tests need, OpenVINO among them.

```bash
./setup.sh
./check.sh          # no model: every task must fail before the fix and pass after it

# one attempt at every task, through a local Ollama signed in to ollama.com
NOPILOT_PROFILE=ollama NOPILOT_MODEL=deepseek-v4.1-flash:1214-cloud NOPILOT_EFFORT=high ./run-nopilot.sh mine.jsonl 1
MODEL=deepseek-v4.1-flash:1214-cloud ./run-claude-code.sh mine.jsonl 1
```

Add task names at the end to run only those. **There is no sandbox.** The model runs commands as you, in `~/nobench-runs`. The tasks also have Dockerfiles and `task.toml` files in [Harbor](https://github.com/harbor-framework/harbor)'s layout.

## What came out of it

DeepSeek V4.1 Flash (Ollama tag `1214-cloud`), five attempts per task, same machine, prompt, time limit and tests, 2026-12-15:

| | nopilot | Claude Code 2.1.347 |
|---|---|---|
| Passed, as graded | 35 of 35 | 34 of 35 |
| Passed, with the test corrected | 35 of 35 | 35 of 35 |
| Time, all attempts | 44 min | 45 min |
| Model turns | 573 | 667 |
| Tokens read, cached included | 22.1M | 38.1M |

Everything else is in [RESULTS.md](RESULTS.md).

## How to read the results

- **The tasks are easy for a good model.** When both sides pass everything, a small difference between them does not show. These figures do not say that the harness is irrelevant on harder work.
- **The rounds measured a harness while it was being built.** Two rounds differ in nopilot's version as well as the model. `tommy-*` files are nopilot under its first name.
- **Round to round, weak models vary a lot.** Muse Glimmer 30B passed three to five of seven on the same graphics card.
- **GPT-6 Luna in OpenCode** is the `harbor-*-openai-luna` and `native-*` files together: 42 of 42 after four attempts that ran out of time were run again. Counted as first tries it is 38 of 42.
- **`...-hung`** is a round lost to a server that stopped answering. It is kept, and says nothing about the model.
- **Most of the early rounds used older scripts** than the two here, with the same prompt and tests. The Copilot CLI, Codex and OpenCode runners are not included.
- **The answers are public.** The fixes and their tests are in NoLlama's history, so a model may have seen them, and one with web access can look them up.

## When the test was wrong

Twice a correct fix was failed by my test. The recorded grades are left as they were, and `results/corrections.jsonl` lists both.

1. The keep-alive test set a timer to 0, meaning "always". The model's fix read 0 as "off", as timers usually do. After the change I graded all 161 attempts I still had on those two tasks again: one changed, this one.
2. A reload test replaced the function where the model had put its fix, so the fix never ran.

## License

MIT. The two user reports quoted in the tasks belong to the people who wrote them.

Tommy Leonhardsen ([@aweussom](https://github.com/aweussom))
