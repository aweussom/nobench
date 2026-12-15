# NoLlama: a request ends after zero tokens when another one just finished

`/app` holds NoLlama, an OpenAI-compatible server for Intel devices (`nollama.py`, one file). With OpenCode as
the client, answers sometimes come back empty: the server logs `0 tokens ... (cancelled)` for a request nobody
cancelled. OpenCode sends a short title request beside every turn, so two streaming requests for the same device
always overlap.

The order of events that triggers it:

1. Request A streams to the end; the client has received `data: [DONE]`, but A's generator has not been closed
   yet.
2. Request B takes the device lock and starts (it is in prefill).
3. A's generator is closed now. Its cleanup stops B.

Find the cause in `DeviceSlot` and fix it. After the fix:

- closing a finished request's stream must not affect a later request on the same slot; B streams its full
  answer with `finish_reason` `stop`;
- `slot.cancel()` (the `/v1/cancel` route) must still stop the request that is running: its stream ends with
  `finish_reason` `cancelled`;
- a client that disconnects must still stop its own generation.

The tests build a `DeviceSlot` without calling `__init__` and set only these attributes: `lock`, `_cancel` (a
`threading.Event`), `_stream_error`, `device_name`, `model_name`, `pipe`, `last_used`, `last_ttft_ms`,
`think_preseeded`. Do not rely on other instance attributes. They call
`slot.stream_llm(messages, gen, request_id, 0, time.perf_counter())` and `slot.cancel()`, with a fake pipe whose
`generate(history, gen, streamer)` stops when `streamer(token)` returns true.

No model or GPU is needed. `tests/test_stream_tools.py` shows how the existing tests fake a pipeline; if your
change alters an interface that file fakes, update the file.
