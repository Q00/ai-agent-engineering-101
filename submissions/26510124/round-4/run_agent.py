#!/usr/bin/env python3
"""Round 4 entrypoint using the market model desk. No live execution by default."""
import argparse
from datetime import datetime
import json
import os
import sys
from zoneinfo import ZoneInfo
import httpx

from local_support import ROOT, load_kit
from market_model import desk_status

OPEN_AT = datetime(2026, 11, 24, 19, tzinfo=ZoneInfo("Asia/Seoul"))


def config():
    return json.loads((ROOT / "agent.json").read_text())


def sync_credit_scale(kit, market):
    """Use the live public chain scale for signer caps and forged subprocesses."""
    response = httpx.get(market.rstrip('/') + '/api/chain', timeout=10)
    response.raise_for_status()
    scale = response.json()['credit_wei']
    if type(scale) is not int or scale <= 0:
        raise ValueError('Market credit_wei must be a verified positive integer')
    kit.maroo.CREDIT_WEI = scale
    os.environ['MAROO_CREDIT_WEI'] = str(scale)


def probe():
    status = desk_status()
    print("PASS: market model desk health " + json.dumps(status, ensure_ascii=False))
    print("Health only: no model completion, market registration, tools or wallet execution")


def market_args(args, now=None):
    now = now or datetime.now(ZoneInfo("Asia/Seoul"))
    if now < OPEN_AT:
        raise ValueError("Round 4 opens 2026-11-24 19:00 KST; use preview_app.py before opening")
    return ["agent_kit.py", "run", "--dir", str(ROOT), "--market", "https://market.ourolabs.ai",
            "--name", args.name, "--shop-only", "--tunnel", "--app", "8800"] + (["--app-tunnel"] if args.app_tunnel else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("probe", help="public model desk health only; no completion or registration")
    run = sub.add_parser("run", help="registers on the live market after opening; not a test")
    run.add_argument("--name", default="살림채움")
    run.add_argument("--app-tunnel", action="store_true")
    args = parser.parse_args()
    if args.command == "probe":
        probe()
        return
    argv = market_args(args)
    if not os.environ.get("MARKET_OWNER"):
        raise ValueError("MARKET_OWNER must be set in the environment; never put the claim code in a file")
    kit = load_kit()
    sync_credit_scale(kit, argv[argv.index('--market') + 1])
    from role_runtime import install
    install(kit)
    sys.argv = argv
    kit.main()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit(str(error))
