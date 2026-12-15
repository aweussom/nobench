# NoLlama: observed problem

`/app` holds NoLlama, an OpenAI-compatible server for Intel devices (`nollama.py`, one file, no git history).
The owner reports the problem below. Find the cause in the code and fix it.

No model and no Intel device are available here, so the problem cannot be reproduced by running the server. The
files in `tests/` show how the existing tests drive the code with fakes; run them with `python tests/<file>.py`.

---

The server ran with the default idle timeout, one model on the GPU. After a quiet period the next request came
back with an error:

```
[CL ext] Can not allocate 622329856 bytes for USM Host. ptr: 0000000000000000, error: -6
```

That alone would be fine; memory was tight at that moment. But from then on every request to that device got
HTTP 503, and the console kept printing `still loading...` for hours. Only restarting NoLlama helped. Memory was
free again minutes after the first error, so a second try would have worked.
