"""Compare public Shop ranks without assuming the private scoring formula."""

from dataclasses import dataclass


ACTIVITY = frozenset({"settle", "supply", "result", "review", "broken", "refund", "expire", "storage", "bankrupt"})


@dataclass(frozen=True)
class ShopRank:
    name: str
    rank: int | None
    alive: bool | None
    card: str


@dataclass(frozen=True)
class Board:
    round: int
    at: int
    seq: int
    shops: dict[str, ShopRank]


def board_snapshot(payload, at, seq):
    if payload.get("round") != 4 or payload.get("current") != 4 or payload.get("ranks_only") is not True:
        return None
    shops = {}
    for row in payload.get("shops", []):
        owner = row.get("owner") or {}
        login = owner.get("login") if isinstance(owner, dict) else None
        name = row.get("name")
        if not isinstance(name, str) or not name:
            continue
        key = f"@{login.casefold()}" if isinstance(login, str) and login else f"shop:{name}"
        if key in shops:
            return None  # Ambiguous identity across multiple board entries.
        rank = row.get("rank")
        shops[key] = ShopRank(name, rank if type(rank) is int and rank > 0 else None, row.get("alive"),
                              str(row.get("card") or "").split("/.well-known/", 1)[0].rstrip("/"))
    return Board(4, at, seq, shops)


def isolated_change(before, after, confirmed, events):
    """Keep rank movement only for stable boards and a single visible activity source."""
    if not (before.round == after.round == confirmed.round
            and before.at < after.at < confirmed.at <= before.at + 180 and confirmed.at - after.at >= 10
            and before.seq < after.seq == confirmed.seq and after.shops == confirmed.shops
            and before.shops.keys() == after.shops.keys()
            and all(before.shops[key].alive == after.shops[key].alive for key in before.shops)):
        return None
    if [event.get("seq") for event in events] != list(range(before.seq + 1, after.seq + 1)):
        return None
    aliases = {}
    for key, row in after.shops.items():
        for alias in (row.name, row.card):
            if alias:
                aliases.setdefault(alias, set()).add(key)
    actor = None
    kinds = {}
    for event in events:
        k = event.get("kind")
        if event.get("round") != before.round or k in {"join", "round", "grant"}:
            return None
        if k not in ACTIVITY:
            continue
        name = (event.get("data") or {}).get("shop")
        matches = aliases.get(name.rstrip("/"), ()) if isinstance(name, str) else ()
        if len(matches) != 1:
            return None
        key = next(iter(matches))
        if actor is not None and actor != key:
            return None
        actor = key
        kinds[k] = kinds.get(k, 0) + 1
    if actor is None:
        return None
    first, last = before.shops[actor].rank, after.shops[actor].rank
    newly_ranked = first is None and last is not None
    if last is None or (first is not None and first == last and any(
        before.shops[k].rank != after.shops[k].rank for k in after.shops if k != actor
    )):
        return None
    return {"actor": actor, "rank_before": first, "rank_after": last, "newly_ranked": newly_ranked,
            "event_counts": kinds, "seq_from_exclusive": before.seq, "seq_to": after.seq,
            "comparison_shops": len(after.shops) - 1, "as_of": confirmed.at}
