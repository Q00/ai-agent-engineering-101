"""Resolve our sealed ledger rows against verified, locally cached proofs."""
import hashlib
import json
import os
from pathlib import Path
import tempfile


def is_ours(data):
    shop = data.get("shop")
    return isinstance(shop, str) and (
        shop == "lee-sungsoo" or
        shop.rstrip("/") == "https://<shop-public-url>:8443"
    )


def hydrate_rows(events, agent):
    cache = Path(agent) / "data" / "archive" / "sealed"
    return [hydrate(event, cache) for event in events]


def verify(event, reply):
    public = event["data"]
    if not isinstance(reply, list) or len(reply) != 1 or not isinstance(reply[0], dict):
        raise ValueError("unexpected sealed ledger reply")
    record = reply[0]
    if record.get("seq") != event["seq"] or record.get("kind") != event["kind"]:
        raise ValueError("sealed ledger reply identifies another event")
    data = record.get("data")
    if not isinstance(data, dict):
        raise ValueError("sealed ledger reply has no data")
    salt = record.get("salt")
    if not isinstance(salt, str) or not salt:
        raise ValueError("sealed ledger reply has no salt")
    seal = public["sealed"]
    if record.get("sealed") != seal or any(
            data.get(key) != value for key, value in public.items() if key != "sealed"):
        raise ValueError("sealed ledger reply contradicts the public event")
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False)
    if hashlib.sha256((salt + canonical).encode()).hexdigest() != seal:
        raise ValueError("sealed ledger hash mismatch")
    return dict(event, data={**public, **data})


def hydrate(event, cache, fetch=None):
    """Return an enriched copy; fetch is available only inside the shop tool."""
    data = event.get("data", {})
    if (event.get("kind") not in {"settle", "broken"} or "sealed" not in data
            or not is_ours(data)):
        return event
    seq = event["seq"]
    if type(seq) is not int or seq < 1:
        raise ValueError("invalid sealed ledger sequence")
    path = Path(cache) / str(seq)
    try:
        with path.open(encoding="utf-8") as stream:
            return verify(event, json.load(stream))
    except (FileNotFoundError, ValueError):
        if fetch is None:
            return event
    proof = fetch(seq)
    resolved = verify(event, proof)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".proof-", delete=False) as stream:
        json.dump(proof, stream, ensure_ascii=False)
        name = stream.name
    os.replace(name, path)
    return resolved
