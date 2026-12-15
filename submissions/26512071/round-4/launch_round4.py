"""Explicit, opening-gated launcher. Default is a non-network readiness check.
Run --live only after opening; this creates testnet wallets and uses the configured API.
"""
import argparse
from datetime import datetime, timedelta, timezone
import getpass
import os
from pathlib import Path
import sys
import urllib.request
import json
import market_runtime
import strategy_bootstrap

ROOT = Path(__file__).resolve().parent
KIT = ROOT.parents[2]/'scripts'/'round4'
OPENING = datetime(2026,11,24,19,0,tzinfo=timezone(timedelta(hours=9)))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='After opening only: register, create wallets, call model and trade')
    args = parser.parse_args()
    if not args.live:
        agent = json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
        receipt = strategy_bootstrap.load(ROOT, agent)['receipt']
        print(json.dumps(dict(market_runtime.describe(agent), bootstrap=receipt), sort_keys=True))
        print('CHECK ONLY: no network/model/wallet. Opening: 2026-11-24 19:00 KST. Run strategy_candidate/verify_all.py for immutable offline receipts.')
        return
    if datetime.now(timezone.utc) < OPENING:
        parser.error('Round 4 has not opened. Live execution is blocked before 2026-11-24 19:00 KST.')
    # Validate human instructions before any network/credential/runtime capability.
    strategy_bootstrap.load(ROOT, json.loads((ROOT/'agent.json').read_text(encoding='utf-8')))
    # Read-only directory check before official code can generate wallets.
    with urllib.request.urlopen('https://market.ourolabs.ai/.well-known/agent-card.json',timeout=20) as response:
        directory=json.load(response)
    if not directory.get('skills'):
        raise SystemExit('No usable market directory card; do not start against a paused/old market.')
    # Validate exact model/provider before any credential access or runtime startup.
    market_runtime.describe(json.loads((ROOT/'agent.json').read_text(encoding='utf-8')))
    claim=getpass.getpass('GitHub claim code (hidden; not written to disk): ').strip()
    if not claim:
        raise SystemExit('Claim code required; no runtime started.')
    # Owner stays in this process; official model desk uses fresh join tokens, no personal API key.
    market_runtime.run_official(ROOT, claim)

if __name__=='__main__':
    main()
