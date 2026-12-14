"""python ops/test_customer_memory.py : affinity decay, claims vs facts, open issue, tier, card budget."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import customer_memory as cm  # noqa: E402

H = 3600
t0 = 1_796_000_000.0

# decay: one settle, 24 h later ~ 0.15 * 0.985^24 (persona_mind: ~70% of a feeling left after a real day)
a = cm.affinity([(t0, "settle", "")], t0 + 24 * H)
assert abs(a - round(0.15 * 0.985 ** 24, 3)) < 1e-3, a
# reinforcement: two settles beat one; a break pulls below zero; clamp at -1
assert cm.affinity([(t0, "settle", ""), (t0 + H, "settle", "")], t0 + H) > cm.affinity([(t0 + H, "settle", "")], t0 + H)
assert cm.affinity([(t0, "settle", ""), (t0 + 2 * H, "broken", "")], t0 + 2 * H) < 0
assert cm.affinity([(t0 + i, "broken", "") for i in range(5)], t0 + 10) == -1.0
# future events ignored, empty is neutral
assert cm.affinity([(t0 + H, "settle", "")], t0) == 0.0 and cm.affinity([], t0) == 0.0

# a claim is not a fact: unverified until the ledger shows a break; resolved when refunded; expired after 48 h
br = [{"ts": t0, "order": "o-1", "hours_after_sale": 2.0, "warranty_hours": 24}]
c = cm.claims([(t0 + H, "휴지가 고장 났어요 환불해 주세요")], br, {}, t0 + 2 * H)
assert c[0]["status"] == "verified" and c[0]["order"] == "o-1" and c[0]["until"] is None, c
c = cm.claims([(t0 + H, "환불")], br, {"o-1": t0 + 3 * H}, t0 + 4 * H)
assert c[0]["status"] == "resolved" and c[0]["until"], c
c = cm.claims([(t0, "환불 못 받았어요")], [], {}, t0 + 49 * H)
assert c[0]["status"] == "expired", c
assert cm.claims([(t0, "환불")], [], {}, t0 + H)[0]["status"] == "unverified"

# open issue: refund owed inside warranty comes first, with the settle amount
i = cm.open_issue(br, {}, {"o-1": 4878}, [(t0 + H, "환불")], None, t0 + 2 * H)
assert i == {"kind": "refund_due", "order": "o-1", "amount": 4878, "since": cm.fmt(t0)}, i
assert cm.open_issue(br, {"o-1": t0 + H}, {}, [], None, t0 + 2 * H) is None             # refunded
assert cm.open_issue([dict(br[0], warranty_hours=0)], {}, {}, [], None, t0 + H) is None   # no warranty -> nothing owed
i = cm.open_issue([], {}, {}, [(t0, "고장")], None, t0 + H)
assert i["kind"] == "complaint"
assert cm.open_issue([], {}, {}, [(t0, "고장")], t0 + 0.5 * H, t0 + H) is None             # bought again after it
assert cm.open_issue([], {}, {}, [(t0, "고장")], None, t0 + 25 * H) is None                 # 24 h old

# mood is short-term
assert cm.mood(t0, True, t0 + H)["word"] == "불만" and cm.mood(t0, False, t0 + 3 * H) is None

# tiers
assert cm.tier(3, False, 0.3, None, t0, t0) == "regular"
assert cm.tier(3, False, 0.3, {"kind": "refund_due"}, t0, t0) == "at_risk"
assert cm.tier(1, False, -0.2, None, t0, t0) == "at_risk"
assert cm.tier(2, False, 0.0, None, t0, t0 + 73 * H) == "lost"
assert cm.tier(0, True, 0.0, None, t0, t0) == "returning" and cm.tier(0, False, 0.0, None, t0, t0) == "new"

# card: strongest + latest, within budget
ev = [(t0 + i * 60, "missed", "") for i in range(30)] + [(t0 - H, "broken", "2.0h")]
s = cm.card(ev, -0.3, "at_risk", {"kind": "refund_due", "order": "o-1", "amount": 4878})
assert len(s) <= cm.CARD_CHARS and "고장" in s and "refund_due o-1 4878" in s, s
print("ok")
