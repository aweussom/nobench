#!/bin/bash
# Fetch NoLlama and make the Python environment its tests need. Linux or WSL, Python 3.12.
# Why outside this repository: the path of the interpreter is in the prompt, and a model that looks around it should
# not land next to the hidden tests.
set -e
DATA=${NOBENCH_DATA:-$HOME/.local/share/nobench}
mkdir -p "$DATA"
if [ ! -d "$DATA/NoLlama" ]; then git clone https://github.com/aweussom/NoLlama.git "$DATA/NoLlama"; fi
if [ ! -d "$DATA/venv" ]; then python3 -m venv "$DATA/venv"; fi
"$DATA/venv/bin/python" -m pip install --quiet flask==3.1.3 numpy==2.4.6 openvino==2026.4.1 openvino-genai==2026.4.1.0 \
    openvino-tokenizers==2026.4.1.0 pillow==12.3.0 soundfile==0.14.0
echo "ready in $DATA"
