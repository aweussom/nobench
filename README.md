# nobench

Eight bugs I had, as a benchmark. It covers two projects of mine and says little about which model is best in general. I use it to choose for my own code.

Four of the bugs come from [NoLlama](https://github.com/aweussom/NoLlama), my server for running models on Intel hardware. The other four come from a private project, a Python engine that plays arranger-keyboard styles; the part that is needed is in `sources/style-engine`. Each task gives a model the code as it was right before the bug was fixed, and a description of the problem. A test the model is not shown decides whether it worked. I use them to see what a model does in [nopilot](https://github.com/aweussom/nopilot), my own harness with one tool, next to what the same model does in a full one.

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

The style engine tasks, added 2026-12-15:

| Task | What is wrong | What the model is told |
|---|---|---|
| `raw-sharp-chords` | `#` in F#m7 is read as the start of a comment | what is heard, and how comments should work |
| `raw-muted-chord` | A held note goes on sounding on a chord it should be silent on | what is heard |
| `raw-long-ending` | An unknown section name is swallowed by the section before it | what is seen, and what should come out |
| `raw-green-check` | A check that compares two engines never fails | what happened, and when it must fail |
| `review-four-faults` | All four at once | that there are four, of which kind, and not where |

## Try it

Linux or WSL, Python 3.12. The first command fetches NoLlama and the Python packages its tests need, OpenVINO among them, and unpacks the style engine.

```bash
./setup.sh
./check.sh          # no model: every task must fail before the fix and pass after it

# one attempt at every task, through a local Ollama signed in to ollama.com
NOPILOT_PROFILE=ollama NOPILOT_MODEL=deepseek-v4.1-flash:1214-cloud NOPILOT_EFFORT=high ./run-nopilot.sh mine.jsonl 1
MODEL=deepseek-v4.1-flash:1214-cloud ./run-claude-code.sh mine.jsonl 1

# OpenCode, with a model that needs no login
OPENCODE=/path/to/linux/opencode MODEL=opencode/deepseek-v4.1-flash-free VARIANT=high ./run-opencode.sh mine.jsonl 1
```

Add task names at the end to run only those. **There is no sandbox.** The model runs commands as you, in `~/nobench-runs`. For OpenCode, `hide.sh` empties the Windows drives, the home directory and `/tmp` for the model, so that it does not come across the fixes; the other two runners do not use it yet. The tasks also have Dockerfiles and `task.toml` files in [Harbor](https://github.com/harbor-framework/harbor)'s layout.

## What came out of it

DeepSeek V4.1 Flash (Ollama tag `1214-cloud`), five attempts per task, same machine, prompt, time limit and tests, 2026-12-15. The seven NoLlama tasks:

| | nopilot | Claude Code 2.1.347 |
|---|---|---|
| Passed, as graded | 35 of 35 | 34 of 35 |
| Passed, with the test corrected | 35 of 35 | 35 of 35 |
| Time, all attempts | 44 min | 45 min |
| Model turns | 573 | 667 |
| Tokens read, cached included | 22.1M | 38.1M |

The five style engine tasks, run the same evening before they were published:

| | nopilot | Claude Code 2.1.347 |
|---|---|---|
| The four with one bug each | 20 of 20 | 20 of 20 |
| Time, those four | 13 min | 10 min |
| `review-four-faults` | 0 of 5 | 0 of 5, two of them out of time |
| Bugs fixed in it, per attempt | 0, 2, 1, 1, 1 | 0, 0, 2, 1, 1 |
| Bugs fixed in it, all | 5 of 20 | 4 of 20 |
| Time, that one | 50 min | 79 min |

Told what is wrong, the model fixes it in about half a minute. Told only that something is wrong, it thinks for seven to sixteen minutes and fixes two of four at best.

- **Claude Opus 5.5** got one try at each in Claude Code, through agents started from a session, not through a runner here. It passed the four, and fixed three of four in `review-four-faults`. One try says little, and it is not in `RESULTS.md`.
- **The free DeepSeek V4.1 Flash in OpenCode** passed 19 of 19 on the four. On `review-four-faults`, the next day, three attempts fixed nothing before the free quota ended in the fourth. One ran out of time. The other two spent a whole answer, 32,000 tokens, on thinking; that is the most this model may write there, and OpenCode then stopped without an error. So this is no fair comparison with the two above. OpenCode dates that model 2026-10-17, so it may not be the same version as `1214`.

Everything else is in [RESULTS.md](RESULTS.md).

## How to read the results

- **Most of the tasks are easy for a good model.** When both sides pass everything, a small difference between them does not show. These figures do not say that the harness is irrelevant on harder work.
- **`review-four-faults` may ask too much.** No attempt, Opus included, found the swallowed section. Its name came from real style files, which are not here, so the model has to see that any unknown name would be swallowed. And the check must also fail when an engine reports failure but leaves a file, which the task text does not say; most DeepSeek attempts fixed only the plainer half. The count of bugs fixed says more than pass or fail, so since 2026-12-16 the test reports each bug as fixed, partly fixed or not, and `RESULTS.md` has a table of it.
- **Times are by the wall clock, and the time limit is not.** In WSL on this machine the two differ: a limit of 900 s is recorded as about 967. It is the same for every harness.
- **The rounds measured a harness while it was being built.** Two rounds differ in nopilot's version as well as the model. `tommy-*` files are nopilot under its first name.
- **Round to round, weak models vary a lot.** Muse Glimmer 30B passed three to five of seven on the same graphics card.
- **GPT-6 Luna in OpenCode** is the `harbor-*-openai-luna` and `native-*` files together: 42 of 42 after four attempts that ran out of time were run again. Counted as first tries it is 38 of 42.
- **`...-hung`** is a round lost to a server that stopped answering. It is kept, and says nothing about the model.
- **Most of the early rounds used older scripts** than the two here, with the same prompt and tests. The Copilot CLI and Codex runners are not included, nor the one used for OpenCode before 2026-12-15.
- **The answers are public.** The fixes and their tests are here and in NoLlama's history, so a model may have seen them, and one with web access can look them up.

## A round that was thrown away

On 2026-12-16 the free model appeared to fix all four bugs in four attempts of five. It had started in the wrong directory, searched the disk and found the tests and the fixes. The round is not in `results/`; what went wrong is in [TODONT.md](TODONT.md). The transcripts of the DeepSeek and Ergo rounds of the day before were searched for the same thing, and none had opened them.

## When the test was wrong

Twice a correct fix was failed by my test. The recorded grades are left as they were, and `results/corrections.jsonl` lists both.

1. The keep-alive test set a timer to 0, meaning "always". The model's fix read 0 as "off", as timers usually do. After the change I graded all 161 attempts I still had on those two tasks again: one changed, this one.
2. A reload test replaced the function where the model had put its fix, so the fix never ran.

## License

MIT. The two user reports quoted in the tasks belong to the people who wrote them.

Tommy Leonhardsen ([@aweussom](https://github.com/aweussom))
