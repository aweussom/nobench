#!/bin/bash
# Fetch NoLlama and make the Python environment its tests need. Linux or WSL, Python 3.12.
# Why outside this repository: the path of the interpreter is in the prompt, and a model that looks around it should
# not land next to the hidden tests.
set -e
DATA=${NOBENCH_DATA:-$HOME/.local/share/nobench}
mkdir -p "$DATA"
if [ ! -d "$DATA/NoLlama" ]; then git clone https://github.com/aweussom/NoLlama.git "$DATA/NoLlama"; fi
# The style engine is kept here as files. The runners want a repository, so it becomes one commit with fixed dates,
# which gives the same commit id everywhere.
if [ ! -d "$DATA/style-engine" ]; then
  new=$DATA/style-engine; mkdir "$new"
  cp -r "$(cd "$(dirname "$0")" && pwd)/sources/style-engine/." "$new"
  git -C "$new" -c init.defaultBranch=main init --quiet
  git -C "$new" -c core.autocrlf=false -c core.fileMode=false add -A -f
  GIT_AUTHOR_DATE='2026-12-14T12:00:00+0000' GIT_COMMITTER_DATE='2026-12-14T12:00:00+0000' \
    git -C "$new" -c user.name=nobench -c user.email=nobench@localhost -c commit.gpgsign=false commit --quiet -m snapshot
fi
if [ ! -d "$DATA/venv" ]; then python3 -m venv "$DATA/venv"; fi
"$DATA/venv/bin/python" -m pip install --quiet flask==3.1.3 numpy==2.4.6 openvino==2026.4.1 openvino-genai==2026.4.1.0 \
    openvino-tokenizers==2026.4.1.0 pillow==12.3.0 soundfile==0.14.0
echo "ready in $DATA"
