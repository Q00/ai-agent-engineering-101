#!/usr/bin/env python3
"""A local stand-in for Maroo testnet, for rehearsals: the market repo's tests/fake_chain.py (a JSON-RPC server that
decodes real signed transactions and keeps balances) on a port, with a faucet.

    python fake_chain_server.py --repo agent-market [--port 8891] [--fund 1000000]

Point both the market and the kit at it with MAROO_RPC_URL=http://127.0.0.1:8891: kit.pay then sends real signed
transfers here and /api/settle reads them back, so on-chain deals work offline and cost nothing.
  - every address gets --fund tOKRW the first time it is seen (balance, nonce, a send or fake_fund), so no faucet
    captcha; --fund 0 turns that off (then a buyer is short of funds until funded)
  - extra JSON-RPC method fake_fund [address, tokrw]: add tOKRW to an address, on top of its first-sight grant
    (rehearsal.py fund does this)
State lives in memory: a restart forgets balances and transactions (the market keeps its own settlements).
"""
import argparse
import sys
import threading
import time
from pathlib import Path

WEI = 10 ** 18


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True, help="the agent-market clone (for tests/fake_chain.py)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8891)
    ap.add_argument("--fund", type=float, default=1_000_000, help="tOKRW for each new address (0: none)")
    a = ap.parse_args()
    sys.path.insert(0, str(Path(a.repo).resolve() / "tests"))
    from eth_account import Account
    from eth_utils import to_checksum_address
    import fake_chain
    if a.host != "127.0.0.1":                     # FakeChain binds 127.0.0.1 itself
        raise SystemExit("--host: the fake chain only listens on 127.0.0.1")
    chain = fake_chain.FakeChain(a.port)
    seen, lock, original = set(), threading.Lock(), chain.call

    def first_sight(address):
        addr = to_checksum_address(address)
        with lock:
            if addr not in seen:
                seen.add(addr)
                if a.fund > 0:
                    chain.fund(addr, int(a.fund * WEI))
                    print(f"[fake-chain] funded {addr} with {a.fund:g} tOKRW", flush=True)

    def call(method, params):
        if method == "fake_fund":
            addr = to_checksum_address(params[0])
            first_sight(addr)                     # a new address gets its grant first, so fake_fund always adds
            with lock:
                chain.fund(addr, int(float(params[1]) * WEI))
            return hex(chain.balances.get(addr, 0))
        if method in ("eth_getBalance", "eth_getTransactionCount") and params:
            first_sight(params[0])
        elif method == "eth_sendRawTransaction" and params:
            first_sight(Account.recover_transaction(params[0]))
        elif method == "eth_chainId":
            return hex(450815)
        elif method == "eth_blockNumber":
            return hex(int(time.time()))
        out = original(method, params)
        if method == "eth_sendRawTransaction":
            t = chain.txs.get(out, {}).get("tx", {})
            print(f"[fake-chain] tx {out[:18]}... {t.get('from')} -> {t.get('to')} {int(t.get('value', '0x0'), 16) / WEI:g} tOKRW",
                  flush=True)
        return out
    chain.call = call
    print(f"[fake-chain] JSON-RPC on http://127.0.0.1:{a.port} (new addresses get {a.fund:g} tOKRW)", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        chain.stop()


if __name__ == "__main__":
    main()
