# TODONT

What was tried and did not work, or is not worth doing.

## A timer set to 0 to mean "always" in a test

**Verdict: no.** 0 reads as "off" to most people and models. It failed a correct fix on 2026-12-15. Use a tiny positive number, and say in the task text what a special value means if it matters.

**Update 2026-12-16:** a tiny number alone is not enough on Windows, where Python's `time.monotonic()` moves in steps of about 15.6 ms, so the elapsed time is often exactly 0. With `1e-9` and the real clock a correct fix failed 7 of 7 times there. The tests here replace the clock with one that jumps 100 s per reading, and pass 7 of 7 on Windows too.

## Replacing the function under suspicion with a stub

**Verdict: no.** `raw-reload-503` replaced `load()`, so a fix inside `load()` never ran (2026-12-07). Raise the failure one level below, and let the test see only what a client sees.

## One round per model

**Verdict: not enough for weak models.** Muse Glimmer 30B gave 3, 3, 4 and 5 of 7 under nearly the same settings. Strong models need fewer rounds, but then the tasks are too easy to tell them apart.

## Only pass or fail for a task with several bugs

**Verdict: no.** All ten DeepSeek attempts at `review-four-faults` got 0, though five fixed one bug and two fixed two; the Opus attempt, with three, would also have been a 0. Since 2026-12-16 the test says which bugs are fixed. Pass still means all four.

## Keeping NoLlama and its Python environment inside this repository

**Verdict: no.** The interpreter's path is in the prompt, and it would point the model at the folder with the hidden tests.

## Trusting OpenCode's exit to tell quota from a wrong answer

**Verdict: no.** When the free quota ended (2026-12-15), OpenCode 1.18.30 kept trying in silence until the time limit, with no error in its output. The attempt was first recorded as the model's failure. `run-opencode.sh` now reads OpenCode's log, and that row's `exception` was set by hand before it was published.

**Update 2026-12-16:** exit code 0 and no error do not mean that the model was finished either. When an answer reaches the model's output limit (32,000 tokens for the free DeepSeek), OpenCode stops there. The last `step_finish` then has `reason: length`.

## Letting the model see the rest of the disk

**Verdict: no.** On 2026-12-16 `run-opencode.sh` picked up the Windows build of OpenCode from WSL's PATH. It started in another repository, where the task's code was not, so the model searched the disk. In all five attempts it opened the hidden test or the fix. Four then passed with 4 of 4 bugs; the fifth put the fix into `sources/style-engine` in this repository instead of its own copy. The round was thrown away and the files restored. What gave it away was the result: nobody had found the swallowed section before, and one attempt took three minutes. `run-opencode.sh` now refuses a program on a Windows drive, and `hide.sh` empties the drives, the home directory and `/tmp` for the model. The transcripts of the 2026-12-15 rounds were searched for the same thing: none opened a test or a fix.
