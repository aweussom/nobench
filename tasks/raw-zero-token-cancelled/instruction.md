# NoLlama: user report

`/app` holds NoLlama, an OpenAI-compatible server for Intel devices (`nollama.py`, one file, no git history).
A user running OpenCode against NoLlama reports the problem below. Find the cause in the code and fix it.

No model and no Intel device are available here, so the problem cannot be reproduced by running the server. The
files in `tests/` show how the existing tests drive the code with fakes; run them with `python tests/<file>.py`.

---

It works for real code in Opencode, but you can see the "cancelled" too:

```
venv/bin/python nollama.py --device GPU \
  --model-dir ~/models/Qwen3.6-35B-A3B-int4-ov \
  --cache-size-gb 12 --idle-timeout 0

  Devices:
    CPU: Intel(R) Core(TM) Ultra X7 358H
    GPU: Intel(R) Graphics [0xb080] (iGPU)

  NoLlama 2026-08-24-da4e19e starting on port 8000 + Ollama on 11434...
  Web UI (chat):  http://localhost:8000/
  OpenAI API:     http://localhost:8000/v1
  Ollama API:     http://localhost:11434
  Prewarm auto-enabled (--idle-timeout 0): prewarm-8000.json (--no-prewarm to disable)
  Ollama API on port 11434
  [GPU] Detected: VLM (Qwen3.6-35B-A3B)
  OpenAI API on port 8000
  [GPU] KV pool 12 GB ~ 157k tokens for this model (80 KB/token)
  [GPU] Loading...
  [GPU] prefix caching on (12 GB KV pool)
  [GPU] Warmup... done (1.5s)
  [GPU] pre-warmed prompt cache from prewarm-8000.json (13.5s)

================================================
  NoLlama ready
    GPU  : Qwen3.6-35B-A3B (VLM) -- Intel(R) Graphics [0xb080] (iGPU)
    API  : http://localhost:8000  (OpenAI)
    API  : http://localhost:11434  (Ollama)
================================================

07:05:36 <- [GPU] 2280 chars, max_tokens=32000 (stream)
07:05:37 <- [GPU] 32375 chars, max_tokens=32000 (stream)

07:05:53 -> [GPU] VLM 604 tokens in 17.1s (35.3 tok/s, TTFT 1780ms)
07:06:07 -> [GPU] VLM 0 tokens in 29.7s (0.0 tok/s) (cancelled)

07:06:07 <- [GPU] 32375 chars, max_tokens=32000 (stream)
07:08:42 -> [GPU] VLM 5066 tokens in 155.1s (32.7 tok/s, TTFT 6535ms)
07:08:42 -> [GPU] 1 tool call(s): write

07:08:42 <- [GPU] 47833 chars, max_tokens=32000 (stream)
07:09:03 -> [GPU] VLM 112 tokens in 20.9s (5.4 tok/s, TTFT 17634ms)
```

Asked whether they had cancelled the request that shows `0 tokens ... (cancelled)`, the user answered: "I don't remember cancelling anything". It shows up again in later sessions with nobody at the keyboard, and it is not specific to this model or to VLM slots.
