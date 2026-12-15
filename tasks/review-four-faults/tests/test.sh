#!/bin/bash
# The hidden test is copied over the agent's tree and must pass.
cd /app
ok=1
cp /tests/test_hidden_review_four_faults.py tests/test_hidden_review_four_faults.py
timeout 240 python tests/test_hidden_review_four_faults.py || ok=0
mkdir -p /logs/verifier
echo $ok > /logs/verifier/reward.txt
