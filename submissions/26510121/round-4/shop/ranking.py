"""Compare public Shop ranks without assuming the private scoring formula."""

from dataclasses import dataclass
import json


ACTIVITY = frozenset({"settle", "supply", "result", "review", "broken", "refund", "expire", "storage", "bankrupt"})
OWN_LOG_ACTIONS = {"warehouse_quote": "도매 견적", "warehouse_pay": "도매 지급", "update_public_card": "카드 갱신",
                   "reply": "응대", "checkout": "checkout 발급", "forum_campaign": "포럼 게시"}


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


@dataclass(frozen=True)
class OwnAction:
    key: str
    at: float
    kind: str
    outcome: str
    source: str
    seq: int | None = None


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


def logged_own_action(entry, key):
    """Extract action metadata without retaining buyer text, quote bodies or checkout tokens."""
    action, at = entry.get("action"), entry.get("ts")
    args, raw = entry.get("args") or {}, entry.get("observation")
    if type(at) not in (int, float) or not isinstance(args, dict):
        return None
    if action == "wholesale_ops" and args.get("op") in {"quote", "pay"}:
        action = f'warehouse_{args["op"]}'
    if action == "forum_ops" and args.get("op") == "post":
        action = "forum_campaign"
    elif action == "local_campaign_post":
        action = "forum_campaign"
    if action not in OWN_LOG_ACTIONS:
        return None
    if action == "reply":
        data = args.get("data")
        kind = "checkout" if isinstance(data, dict) and data.get("checkout_jwt") else "reply"
        outcome = "sent" if raw == "sent" else "unconfirmed"
    else:
        kind, outcome = action, "unconfirmed"
        try:
            outer = json.loads(raw) if isinstance(raw, str) else raw
            result = outer.get("result", {})
            if isinstance(result, dict):
                status = result.get("status")
                post = result.get("post")
                post_id = post.get("post") if isinstance(post, dict) else post
                posted = kind == "forum_campaign" and type(post_id) is int and post_id > 0
                if entry.get("action") == "local_campaign_post" and not posted:
                    return None  # A campaign preview or dry run is not a published event.
                if posted or (kind, status) in {("warehouse_quote", 402), ("warehouse_pay", 200)} or result.get("ok") is True:
                    outcome = "confirmed"
                elif type(status) is int and status >= 400 or outer.get("ok") is False:
                    outcome = "failed"
        except (AttributeError, ValueError):
            pass
    return OwnAction(key, at, kind, outcome, "shop_log")


def own_ledger_actions(events, aliases):
    actions = []
    for event in events:
        data = event.get("data") or {}
        shop, seq, at, kind = data.get("shop"), event.get("seq"), event.get("ts"), event.get("kind")
        if (event.get("round") == 4 and kind in ACTIVITY and isinstance(shop, str)
                and shop.rstrip("/") in aliases and type(seq) is int and type(at) in (int, float)):
            actions.append(OwnAction(f"ledger:{seq}", at, kind, "confirmed", "market_ledger", seq))
    return actions


def own_rank_delta(action, boards, events, own_key, nearby_actions=()):
    """Capture the observed before/after change and visible concurrent market activity."""
    before = next((row for row in reversed(boards) if 0 < action.at - row.at <= 120), None)
    after = next((row for row in boards if 15 <= row.at - action.at <= 120), None)
    if before is None or after is None or own_key not in after.shops:
        return None
    peers, own = {}, {}
    observed = [row for row in events if before.seq < row["seq"] <= after.seq]
    current = after.shops[own_key]
    aliases = {current.name, current.card}
    for event in observed:
        kind = event.get("kind")
        if kind not in ACTIVITY and kind not in {"join", "grant"}:
            continue
        shop = (event.get("data") or {}).get("shop")
        own_shop = isinstance(shop, str) and shop.rstrip("/") in aliases
        counts = own if own_shop else peers
        counts[kind] = counts.get(kind, 0) + 1
    previous = before.shops.get(own_key)
    rank_before, rank_after = previous.rank if previous else None, current.rank
    delta = rank_before - rank_after if rank_before is not None and rank_after is not None else None
    return {"id": action.key, "kind": action.kind, "at": action.at, "source": action.source,
            "outcome": action.outcome, "rank_before": rank_before, "rank_after": rank_after,
            "places_gained": delta, "newly_ranked": rank_before is None and rank_after is not None,
            "before_at": before.at, "after_at": after.at, "before_seq": before.seq, "after_seq": after.seq,
            "membership_changed": before.shops.keys() != after.shops.keys(),
            "ledger_complete": len(observed) == after.seq - before.seq,
            "other_visible_events": peers, "own_visible_events": own,
            "nearby_own_actions": sum(row.key != action.key and before.at < row.at <= after.at for row in nearby_actions)}
