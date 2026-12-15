"""A reload that fails leaves the slot retryable, with the reason in /health.

Why this exists: T-046. On 2026-10-12 an idle-unloaded GPU slot's reload
raised; status stayed 'loading', which routing never serves, so every request
after the first got 503 and the load ticker printed 'still loading...' until
the process was restarted. These tests force the failure with a stubbed
load(), so no model or device is needed.

    venv\\Scripts\\python -m pytest tests\\test_reload_failure.py -q
    venv\\Scripts\\python tests\\test_reload_failure.py          # no pytest needed
"""
import os
import sys
import threading
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nollama  # noqa: E402
from nollama import DeviceSlot, _LoadProgress, _slot_serviceable  # noqa: E402

USM = ("Exception from src\\inference\\src\\cpp\\core.cpp:112:\n"
       "[CL ext] Can not allocate 622329856 bytes for USM Host. "
       "ptr: 0000000000000000, error: -6")
POISON = ("Exception from src\\plugins\\intel_gpu\\src\\runtime\\ocl\\ocl_common.hpp:62:\n"
          "[GPU] CL_OUT_OF_RESOURCES exception.")


def _unloaded_slot():
    slot = DeviceSlot("GPU")
    slot.model_dir = "fake-model"
    slot.model_name = "fake"
    slot.unload()          # pipe is None: no-op, but keep the real path honest
    slot.status = "idle_unloaded"
    return slot


def _failing_load(err):
    def load(self, model_dir):
        self.status = "loading"   # what the real load() does first
        raise RuntimeError(err)
    return load


def _fail_inside_load(slot, err):
    """Make the real DeviceSlot.load() raise err where the owner's log did: when the pipeline is built, after the
    load ticker has started.

    Why: the raw task does not tell the model where the tests reach in, so a fix inside load() must be run too.
    Replacing load() itself (as the diagnosed task's tests may, since its text says so) skipped such fixes; Claude
    Haiku 5.5 failed on that alone in round nl3 (T-017). The checks before the pipeline are stubbed because there
    is no model on disk. In: the slot, the error text. Out: nothing; patches the slot and module globals, which
    later tests leave as they are, since every test patches what it needs.
    """
    def raising_pipeline(*args, **kwargs):
        raise RuntimeError(err)
    nollama.ovg = SimpleNamespace(LLMPipeline=raising_pipeline, VLMPipeline=None,
                                  SchedulerConfig=lambda *a, **k: SimpleNamespace())
    nollama.is_vlm = lambda model_dir: False
    nollama._verify_weights_integrity = lambda model_dir: None
    nollama.ir_runtime_mismatch = lambda model_dir: None
    nollama._gpu_large_alloc_props = lambda *a, **k: {}
    slot._resolve_kv_pool = lambda vlm: None
    slot._preflight_memory = lambda vlm=False: None
    slot.kv_pool_gb = 0


def test_failed_reload_is_retryable_with_reason(monkeypatch=None):
    slot = _unloaded_slot()
    _fail_inside_load(slot, USM)
    try:
        slot.ensure_loaded()
        assert False, "ensure_loaded should re-raise"
    except RuntimeError as e:
        assert "USM Host" in str(e)
    # Raw variant: the status name after a failed reload is the fix's own choice; routing must still serve the slot.
    assert slot.status != "loading"
    assert _slot_serviceable(slot), "routing must still send the next request here"
    assert slot.pipe is None


def test_next_request_retries_and_clears_reason():
    slot = _unloaded_slot()
    _fail_inside_load(slot, USM)
    try:
        slot.ensure_loaded()
    except RuntimeError:
        pass
    calls = []

    def ok_load(self, model_dir):
        calls.append(model_dir)
        self.status = "loading"
        self.pipe = object()

    def ok_warmup(self):
        self.status = "ready"

    slot.load = ok_load.__get__(slot)
    slot.warmup = ok_warmup.__get__(slot)
    slot.ensure_loaded()
    assert calls == ["fake-model"]
    assert slot.status == "ready"




def test_load_progress_ticker_stops_on_abort():
    """The ticker keys on still_loading(); abort() must end it even while the
    status still reads 'loading', which is the state a raising load leaves."""
    saved = nollama.LOAD_HEARTBEAT_SCHEDULE
    nollama.LOAD_HEARTBEAT_SCHEDULE = [0.05]
    try:
        before = threading.active_count()
        p = _LoadProgress("GPU", "fake-model", still_loading=lambda: True)
        p.start()
        time.sleep(0.12)
        p.abort()
        time.sleep(0.2)
        assert threading.active_count() <= before
    finally:
        nollama.LOAD_HEARTBEAT_SCHEDULE = saved


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
