"""Connect public posts to independently obtained ledger facts."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PublicReference:
    seq: int
    kind: str
    house_posts: tuple[int, ...]


def linked_market_facts(posts, ledger, *, round_number, now, max_age=3600, limit=10):
    """Several neighbors discussing one transaction still provide a single fact."""
    relevant = {}
    for event in ledger:
        number, stamp = event.get("seq"), event.get("ts")
        if (type(number) is int and event.get("round") == round_number
                and type(stamp) in {int, float} and 0 <= now - stamp <= max_age
                and event.get("kind") in {"settle", "broken", "refund"}):
            relevant[number] = event["kind"]
    refs = {}
    for post in posts:
        ident, stamp = post.get("id"), post.get("ts")
        if (post.get("round") != round_number or post.get("role") != "buyer" or type(ident) is not int
                or type(stamp) not in {int, float} or not 0 <= now - stamp <= max_age):
            continue
        references = post.get("refs")
        if not isinstance(references, (list, tuple)):
            continue
        for raw in references[:10]:
            seq = raw.get("seq") if isinstance(raw, dict) else raw
            if type(seq) is int and seq in relevant:
                refs.setdefault(seq, set()).add(ident)
    return tuple(PublicReference(seq, relevant[seq], tuple(sorted(refs[seq]))[:3])
                 for seq in sorted(refs, reverse=True)[:max(0, min(20, limit))])
