#!/usr/bin/env python3
"""Replaced on 11-25 21:00 by consult.py (HQ 컨설팅, Codex). This file stays because the 3-hourly scheduler calls it.

The brief told the branch manager which items to buy. Buying has been a rule since 11-25 12:00 (data/buy_plan.json),
so the brief and the plan could disagree. The same 3-hourly slot now runs the diagnosis loop instead: one model call
on the owner's Codex plan, not two. The earlier briefs are in hq/briefs.jsonl.
"""
import subprocess, sys
from pathlib import Path

if __name__ == "__main__":
    sys.exit(subprocess.call([sys.executable, str(Path(__file__).with_name("consult.py"))] + sys.argv[1:]))
