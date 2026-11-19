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
import winreg

ROOT = Path(__file__).resolve().parent
KIT = ROOT.parents[2]/'scripts'/'round4'
OPENING = datetime(2026,11,24,19,0,tzinfo=timezone(timedelta(hours=9)))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='After opening only: register, create wallets, call model and trade')
    args = parser.parse_args()
    if not args.live:
        print('CHECK ONLY: no network/model/wallet. Opening: 2026-11-24 19:00 KST. Run verify_offline.py for tests.')
        return
    if datetime.now(timezone.utc) < OPENING:
        parser.error('Round 4 has not opened. Live execution is blocked before 2026-11-24 19:00 KST.')
    # Read-only directory check before official code can generate wallets.
    with urllib.request.urlopen('https://market.ourolabs.ai/.well-known/agent-card.json',timeout=20) as response:
        directory=json.load(response)
    if not directory.get('skills'):
        raise SystemExit('No usable market directory card; do not start against a paused/old market.')
    if not os.environ.get('OPENAI_API_KEY'):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment') as key:
                os.environ['OPENAI_API_KEY']=winreg.QueryValueEx(key,'OPENAI_API_KEY')[0]
        except OSError:
            raise SystemExit('OPENAI_API_KEY is absent. Configure it privately; do not paste it in chat.')
    claim=getpass.getpass('GitHub claim code (hidden; not written to disk): ').strip()
    if not claim:
        raise SystemExit('Claim code required; no runtime started.')
    sys.path.insert(0,str(KIT))
    import agent_kit
    # In-process argv only: claim is not in a child process command line.
    sys.argv=[str(KIT/'agent_kit.py'),'run','--dir',str(ROOT),'--market','https://market.ourolabs.ai',
              '--name','fair-furniture','--owner',claim,'--tunnel','--port','18940','--app','18840','--app-tunnel']
    agent_kit.main()

if __name__=='__main__':
    main()
