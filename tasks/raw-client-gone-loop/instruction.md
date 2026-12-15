# NoLlama: user report

`/app` holds NoLlama, an OpenAI-compatible server for Intel devices (`nollama.py`, one file, no git history).
A user reports the problem below. Find the cause in the code and fix it.

No model and no Intel device are available here, so the problem cannot be reproduced by running the server. The
files in `tests/` show how the existing tests drive the code with fakes; run them with `python tests/<file>.py`.

---

[GPU] client gone after YYY s, XXXX tokens sent (generation stops at its next token)

Hi! 

I am facing strange behaviour with normal and nightly builds - after some time NoLlama (latest 2026-09-18-7009b3c) send me `[GPU] client gone after 768.1s, 3980 tokens sent (generation stops at its next token)` error and query loops in OpenCode (latest 1.18.34). Context Length is enough. Models are Qwen3-Coder-30B and Qwen3.8-27B.
[GPU.0]: Intel(R) Arc(TM) 140T GPU (64GB) (iGPU)  driver 32.0.101.9033
OpenVINO 2026.4.0-22959-99c81491cc3-releases/2026/4
genai 2026.4.0.0-3407-7ea2546852a

NoLlama start command `python nollama.py --idle-timeout 0 --ollama-port 11333 --model-dir "C:\Users\user\models\Qwen3-Coder-30B-A3B-Instruct-int8-ov\" --device GPU --vscode-compat`

NoLlama log is below.

```
16:30:15 <- [GPU] 40034 chars, max_tokens=32000 (stream)
16:31:55 -> [GPU] 144 tokens in 100.2s (1.4 tok/s, TTFT 81931ms)
16:31:55 -> [GPU] 1 tool call(s): glob

16:31:56 <- [GPU] 48802 chars, max_tokens=32000 (stream)
16:32:59 -> [GPU] 44 tokens in 62.6s (0.7 tok/s, TTFT 54313ms)
16:32:59 -> [GPU] 1 tool call(s): read

16:33:00 <- [GPU] 49748 chars, max_tokens=32000 (stream)
16:33:15 -> [GPU] 33 tokens in 15.5s (2.1 tok/s, TTFT 8812ms)
16:33:15 -> [GPU] 1 tool call(s): read

16:33:16 <- [GPU] 55795 chars, max_tokens=32000 (stream)

16:39:36 <- [GPU] 55795 chars, max_tokens=32000 (stream)
16:46:04 -> [GPU] client gone after 768.1s, 3980 tokens sent (generation stops at its next token)

16:51:45 <- [GPU] 55795 chars, max_tokens=32000 (stream)
16:53:57 -> [GPU] client gone after 860.6s, 3820 tokens sent (generation stops at its next token)

16:59:29 <- [GPU] 55795 chars, max_tokens=32000 (stream)
17:01:12 -> [GPU] client gone after 567.6s, 3820 tokens sent (generation stops at its next token)

17:06:52 <- [GPU] 55795 chars, max_tokens=32000 (stream)
17:08:25 -> [GPU] client gone after 536.3s, 3820 tokens sent (generation stops at its next token)
```
