#!/bin/bash
# The hidden test is copied over the agent's tree and must pass.
cd /app
ok=1
cp /tests/test_hidden_long_ending.py tests/test_hidden_long_ending.py
timeout 240 python tests/test_hidden_long_ending.py || ok=0
mkdir -p /logs/verifier
echo $ok > /logs/verifier/reward.txt
