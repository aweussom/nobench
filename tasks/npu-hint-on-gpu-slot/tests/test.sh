#!/bin/bash
# The hidden test, written for the owner's fix, is copied over the agent's tree and must pass.
cd /app
ok=1
cp /tests/test_npu_pin.py tests/test_npu_pin.py
echo "=== tests/test_npu_pin.py"
timeout 240 python tests/test_npu_pin.py || ok=0
mkdir -p /logs/verifier
echo $ok > /logs/verifier/reward.txt
