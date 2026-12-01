"""Step 1 input: the real Round 4 trade snapshotted in source/ by pull_source.py."""

import base64
import hashlib
import json

from eth_account import Account
from eth_account.messages import encode_defunct

from .common import ROOT, load_json

SOURCE_FILES = [
    "source/talk_turn.json",
    "source/react_shop_desk.json",
    "source/checkout.jwt",
    "source/ledger_events.json",
    "source/chain_info.json",
    "source/chain_txs.json",
]


def b64url_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def checkout_hash(jwt: str) -> str:
    """The form the market ledger stores: base64url(sha256(jwt)) without padding."""
    return base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip("=")


def recover_signer(jwt: str) -> str:
    """EIP-191 personal-message signature over 'header.payload' (ROUND4.md, Wallets)."""
    head, payload, sig = jwt.split(".")
    return Account.recover_message(encode_defunct(text=f"{head}.{payload}"), signature=b64url_decode(sig))


def load():
    jwt = (ROOT / "source/checkout.jwt").read_text(encoding="utf-8").strip()
    events = {e["kind"]: e for e in load_json("source/ledger_events.json")}
    return {
        "talk": load_json("source/talk_turn.json"),
        "react": load_json("source/react_shop_desk.json"),
        "jwt": jwt,
        "header": json.loads(b64url_decode(jwt.split(".")[0])),
        "payload": json.loads(b64url_decode(jwt.split(".")[1])),
        "join": events["join"],
        "order": events["order"],
        "settle": events["settle"],
        "chain_info": load_json("source/chain_info.json"),
        "chain_txs": load_json("source/chain_txs.json"),
    }
