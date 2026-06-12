#!/usr/bin/env python3
"""Cron runner for LLM ICP Scorer - scores new/unscored leads."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm_icp_scorer import run_llm_scorer, show_llm_comparison

# Keep cron runs comfortably below Hermes' 120s script timeout.
count = run_llm_scorer(batch_size=25, max_batches=1)
print(f"\nLLM scored {count} leads this run")
show_llm_comparison(limit=10)
