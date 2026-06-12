#!/usr/bin/env python3
"""Cron runner for ICP Analyzer - backfills scores and ranks queue."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from icp_analyzer import backfill_missing_scores, show_ranking

count = backfill_missing_scores(commit=True)
print(f"Backfilled {count} leads")
show_ranking(limit=10)
