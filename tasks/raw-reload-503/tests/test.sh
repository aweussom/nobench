#!/bin/bash
# The hidden test, written for the owner's fix, is copied over the agent's tree and must pass.
cd /app
ok=1
cp /tests/test_reload_failure.py tests/test_reload_failure.py
echo "=== tests/test_reload_failure.py"
timeout 240 python tests/test_reload_failure.py || ok=0
mkdir -p /logs/verifier
echo $ok > /logs/verifier/reward.txt
