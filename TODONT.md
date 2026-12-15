# TODONT

What was tried and did not work, or is not worth doing.

## A timer set to 0 to mean "always" in a test

**Verdict: no.** 0 reads as "off" to most people and models. It failed a correct fix on 2026-12-15. Use a tiny positive number, and say in the task text what a special value means if it matters.

## Replacing the function under suspicion with a stub

**Verdict: no.** `raw-reload-503` replaced `load()`, so a fix inside `load()` never ran (2026-12-07). Raise the failure one level below, and let the test see only what a client sees.

## One round per model

**Verdict: not enough for weak models.** Muse Glimmer 30B gave 3, 3, 4 and 5 of 7 under nearly the same settings. Strong models need fewer rounds, but then the tasks are too easy to tell them apart.

## Keeping NoLlama and its Python environment inside this repository

**Verdict: no.** The interpreter's path is in the prompt, and it would point the model at the folder with the hidden tests.

## Trusting OpenCode's exit to tell quota from a wrong answer

**Verdict: no.** When the free quota ended (2026-12-15), OpenCode 1.18.30 kept trying in silence until the time limit, with no error in its output. The attempt was first recorded as the model's failure. `run-opencode.sh` now reads OpenCode's log, and that row's `exception` was set by hand before it was published.
