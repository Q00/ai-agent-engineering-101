"""Verify public Round 4 evidence, without treating it as a W13 negotiation log."""

import base64
import json
from pathlib import Path


def validate(source):
    order, settle = source["order"], source["settle"]
    fee_tx, transfer = source["fee_tx"], source["shop_tx"]
    data, chain = settle["data"], source["chain"]
    assert order["kind"] == "order" and order["seq"] == 52146
    assert settle["kind"] == "settle" and settle["seq"] == 52149
    assert order["data"]["order"] == data["order"] and order["data"]["buyer"] == data["buyer"]
    assert data["sku"] == "G0746760c" and data["unit"] == "u-19c5104de255" and data["amount"] == 2750
    assert transfer["to"].lower() == "0x314dbcbfdc613ee66b3ef5916da6350edfbb5b36"
    assert fee_tx["to"].lower() == chain["market_address"].lower()
    assert transfer["from"].lower() == fee_tx["from"].lower()
    credits = []
    for tx, rec, expected_hash in (
        (transfer, source["shop_receipt"], data["tx_hash"]),
        (fee_tx, source["fee_receipt"], data["fee_tx_hash"]),
    ):
        assert tx["hash"] == rec["transactionHash"] == expected_hash and rec["status"] == "0x1"
        assert tx["to"].lower() == rec["to"].lower()
        digest = base64.urlsafe_b64encode(bytes.fromhex(tx["input"].removeprefix("0x"))).decode()
        assert digest.rstrip("=") == data["checkout_hash"]
        value, remainder = divmod(int(tx["value"], 16), chain["credit_wei"])
        assert remainder == 0
        credits.append(value)
    assert credits == [data["amount"] - data["shop_fee"], data["market_fee"]]
    assert source["forum_thread"]["author"] != data["buyer"]
    assert source["forum_reply"]["thread"] == source["forum_thread"]["id"]
    deltas = [-sum(credits), *credits]
    assert sum(deltas) == 0
    return deltas


if __name__ == "__main__":
    evidence = json.loads(Path(__file__).with_name("source.json").read_text(encoding="utf-8"))
    user, seller, platform = validate(evidence)
    print(f"PASS Round 4 chain evidence: user {user}, seller +{seller}, platform +{platform}; sum 0")
    print("Not verified: historical buyer negotiation transcript or raw checkout signature")
