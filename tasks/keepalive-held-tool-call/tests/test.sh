#!/bin/bash
# The hidden test, written for the owner's fix, is copied over the agent's tree and must pass.
cd /app
ok=1
cp /tests/test_stream_tools.py tests/test_stream_tools.py
echo "=== tests/test_stream_tools.py"
timeout 240 python tests/test_stream_tools.py || ok=0
mkdir -p /logs/verifier
echo $ok > /logs/verifier/reward.txt
