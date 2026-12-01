"""Snapshot the real Round 4 trade into source/ (run once by the owner; read-only everywhere).

    uv run python pull_source.py

1. ssh labpc (WSL): reads one line of ~/r4-v1/agent/logs/talk.jsonl (the customer turn) and one line of
   logs/react.jsonl (the shop_desk call whose observation holds the signed checkout JWT). Nothing on labpc is
   written, and no key file (shop_wallet.key, buyer_wallet.key, secrets/, .kit/, meshkit.json) is read.
2. https://market.ourolabs.ai/api/ledger: the order and settle events of the trade and the shop's join event.
3. https://market.ourolabs.ai/api/chain: the market's address and the fee constants.
4. https://rpc-testnet.maroo.io: eth_getTransactionByHash / eth_getTransactionReceipt for both transfers.

A TA without ssh access can re-run steps 2-4 with `uv run python verify.py --online`.
"""

import json
import subprocess
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
SRC = HERE / "source"
MARKET = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io"

TALK_TS = 1795884621.1  # the customer turn answered with the checkout
REACT_LINE = 353  # 0-based line of logs/react.jsonl holding that checkout_jwt
ORDER_SEQ, SETTLE_SEQ = 30061, 30062
JOIN_SEQ = 1190  # lee-sungsoo's join with the URL the settle event names

REMOTE = f"""
cd ~/r4-v1/agent || exit 1
python3 - <<'PY'
import json
talk = [l for l in open("logs/talk.jsonl") if json.loads(l).get("ts") == {TALK_TS}]
react = open("logs/react.jsonl").readlines()[{REACT_LINE}]
print(json.dumps({{"talk": talk, "react": react}}, ensure_ascii=False))
PY
"""


def ledger_events(after: int, seqs: set) -> list:
    rows = httpx.get(f"{MARKET}/api/ledger", params={"after": after}, timeout=30).json()
    return [r for r in rows if r["seq"] in seqs]


def rpc(method: str, tx: str) -> dict:
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": [tx]}
    return httpx.post(RPC, json=body, timeout=30).json()["result"]


def main():
    SRC.mkdir(exist_ok=True)
    out = subprocess.run(
        ["ssh", "labpc", "wsl -- bash -s"],
        input=REMOTE,
        capture_output=True,
        text=True,
        check=True,
    )
    shop = json.loads(out.stdout.strip().splitlines()[-1])
    assert len(shop["talk"]) == 1, shop["talk"]
    (SRC / "talk_turn.json").write_text(shop["talk"][0], encoding="utf-8")
    (SRC / "react_shop_desk.json").write_text(shop["react"], encoding="utf-8")
    jwt = json.loads(json.loads(shop["react"])["observation"])["result"]["data"][
        "checkout_jwt"
    ]
    (SRC / "checkout.jwt").write_text(jwt + "\n", encoding="utf-8")

    events = ledger_events(JOIN_SEQ - 1, {JOIN_SEQ}) + ledger_events(
        ORDER_SEQ - 1, {ORDER_SEQ, SETTLE_SEQ}
    )
    (SRC / "ledger_events.json").write_text(
        json.dumps(events, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    (SRC / "chain_info.json").write_text(
        json.dumps(httpx.get(f"{MARKET}/api/chain", timeout=30).json(), indent=1)
        + "\n",
        encoding="utf-8",
    )

    settle = next(e for e in events if e["seq"] == SETTLE_SEQ)["data"]
    keep_tx = ("hash", "from", "to", "value", "input", "blockNumber")
    keep_rc = ("transactionHash", "status", "blockNumber", "from", "to")
    chain = {}
    for name in ("tx_hash", "fee_tx_hash"):
        tx = settle[name]
        t, r = rpc("eth_getTransactionByHash", tx), rpc("eth_getTransactionReceipt", tx)
        chain[name] = {
            "tx": {k: t[k] for k in keep_tx},
            "receipt": {k: r[k] for k in keep_rc},
        }
    (SRC / "chain_txs.json").write_text(
        json.dumps(chain, indent=1) + "\n", encoding="utf-8"
    )
    print("wrote", ", ".join(sorted(p.name for p in SRC.iterdir())))


if __name__ == "__main__":
    main()
