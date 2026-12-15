# NoLlama: NPU advice shown for a GPU error

`/app` holds NoLlama, an OpenAI-compatible server for Intel devices (`nollama.py`, one file).
`explain_genai_error(exc, slot=None)` turns an OpenVINO exception into a message for the user. One branch
recognises the NPU compile failure by the text `AUTO_DETECT` and tells the user to pass `--npu-platform`.

`AUTO_DETECT` is a token OpenVINO uses in other places too. When the failing slot is a GPU slot
(`slot.device_name == "GPU"`) and the message merely mentions `AUTO_DETECT`, the user is told to pass
`--npu-platform`, which cannot help.

Fix `explain_genai_error` so the NPU advice is given only when the slot is an NPU slot, or when the caller
passes no slot at all (many call sites have none; they keep the hint). A GPU slot with such a message must fall
through to the normal handling.

Done when `explain_genai_error` behaves as described. No model or GPU is needed. Note that
`tests/test_npu_pin.py` imports `pytest`, which is not installed here and is not a NoLlama dependency.
