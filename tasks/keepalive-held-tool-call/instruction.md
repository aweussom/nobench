# NoLlama: client gives up during a long tool call

`/app` holds NoLlama, an OpenAI-compatible server for Intel devices (`nollama.py`, one file). A user reports
this with OpenCode as the client and a tool-calling model on a slow iGPU:

```
16:33:16 <- [GPU] 55795 chars, max_tokens=32000 (stream)
16:39:36 <- [GPU] 55795 chars, max_tokens=32000 (stream)
16:46:04 -> [GPU] client gone after 768.1s, 3980 tokens sent (generation stops at its next token)
16:51:45 <- [GPU] 55795 chars, max_tokens=32000 (stream)
16:53:57 -> [GPU] client gone after 860.6s, 3820 tokens sent (generation stops at its next token)
```

The same request comes back again and again. The model is writing one long tool call (a whole file for a write
tool). While the streamed tool-call path holds back the text of a call until the call is complete, nothing at
all goes out on the connection, so the client times out and resends the turn.

Fix `nollama.py` so that a streamed tool turn keeps the connection alive while a call is being held back: when
nothing has been written for `HEARTBEAT_SECS`, send a chunk whose delta has empty `content` (`""`). The
keep-alive chunks must carry no text, and the tool call must still arrive complete and correct once it is
finished.

Done when the existing tests still pass (`python tests/test_stream_tools.py`) and a held tool call of many
tokens produces keep-alive chunks. No model or GPU is needed; the tests use fakes.
