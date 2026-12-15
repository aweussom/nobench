# NoLlama: after one failed reload the device never answers again

`/app` holds NoLlama, an OpenAI-compatible server for Intel devices (`nollama.py`, one file). A device slot
unloads its model after an idle period (status `idle_unloaded`) and reloads it on the next request through
`DeviceSlot.ensure_loaded()`.

Observed on a GPU slot: the reload raised once (`[CL ext] Can not allocate ... bytes for USM Host`). From then on
every request got 503 and the console printed `still loading...` until the process was restarted. `load()` sets
`status = "loading"` first; when it raises, nothing moves the slot out of that state, and routing
(`_slot_serviceable`) never serves a slot that is `loading`.

Fix `ensure_loaded()` so that a failed reload is handled:

- the exception still reaches the caller (re-raised, original message kept);
- the slot goes back to `status == "idle_unloaded"` with `pipe` set to `None`, so `_slot_serviceable(slot)` is
  true and the next request tries the reload again;
- `slot.error_reason` holds a text that contains `reload failed` and the original error message; it shows up as
  `slot.info["reason"]` (the `/health` data);
- a later reload that succeeds ends with `status == "ready"` and `error_reason` `None`;
- a warmup that fails during a reload counts as a failed reload. `warmup()` does not raise: it sets
  `status = "error"` and `error_reason = "warmup failed: ..."`. `ensure_loaded()` must then raise a
  `RuntimeError` carrying that reason and leave the slot `idle_unloaded` and serviceable;
- the exception to all this is a poisoned GPU driver context (`_is_poisoned_context_error(e)`, the
  `CL_OUT_OF_RESOURCES` case). Such a slot must not be retried: it ends in `status == "error"`, not
  serviceable, with `poisoned` in `error_reason`;
- the load progress ticker (`_LoadProgress`) must stop when a load fails.

No model or GPU is needed; the tests replace `load()` and `warmup()` on a `DeviceSlot("GPU")` with stubs.
