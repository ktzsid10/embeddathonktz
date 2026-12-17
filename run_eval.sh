#!/bin/bash
# Phase 4 runner: full evaluation with keyword baseline
cd /mnt/v/BHARATGEN/kisansetu || exit 1
export EMBED_OFFLINE="${EMBED_OFFLINE:-1}"
export PYTHONPATH=/mnt/v/BHARATGEN/kisansetu
~/venvs/kisansetu/bin/python -m src.eval --baseline 2>&1 | tee results/eval_run.log
echo "EXIT_CODE=${PIPESTATUS[0]}"
