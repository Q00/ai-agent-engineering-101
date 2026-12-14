#!/usr/bin/env python3
"""buyer_profiles.json computed by code every 5 min (ops/owner_desk.py tick), for a2a_handler to read as data.

Why (11-29): the goal asked the agent's memory tool to build it at each REVIEW since 11-28 22:40 and it never
appeared; our repeat-buyer share is 14% against the leaders' 27-51% (benchmark.json), and the regular's 5% discount
on the card means nothing while the handler has no list of regulars. Like benchmark.json, it is a fact table the
agent should not spend model steps on.

  buyers.<name>   settles (with us, from the ledger), bought_before, last_bought, skus, spent,
                  asks (inquiries in customers.jsonl), refused (words the buyer said they will not buy), grade_floor
  12-01 customer memory (ops/customer_memory.py): affinity (-1..+1, decays x0.985/h), tier, open_issue, claims
                  (said, not yet verified), mood (2 h), card (<=400 chars, strongest+latest events). Top-level tiers,
                  open_issues and a once-a-day reflection row in ops/customer_memory_daily.jsonl.
"""
import fcntl
import json
import re
import time
from collections import defaultdict
from pathlib import Path

import customer_memory as cm
import market_clock

R = Path(__file__).resolve().parent.parent
SHOP_URL = "https://shop.hermes-market.shop"
WEEK = 7 * 86400
REFUSE = re.compile(r"([가-힣]{2,6})(?:은|는|랑|와|과)?\s?[^.?!]{0,10}(?:안 살|안 사|사지 않|찾는 게 아니|필요 없|됐습니다)")
FLOOR = re.compile(r"([AB])\s?등급\s?이상")
# a complaint about US: a refund, or something we sold breaking ("세탁기가 고장 나서 교체" is a reason to shop, not a complaint)
# "불량 시 교환·환불 조건" and "환불 문의가 아니라" are questions about terms, not grievances (11-28 전정순)
COMPLAIN = re.compile(r"환불\s?(?:해\s?주|받|요청|안 |못 |해야|부탁)|불량(?:품)?(?:이었|이에요|이네|이라)|돌려 ?주"
                      r"|(?:지난번|저번|전에|여기서|산|샀던|샀는데|구매한)[^.?!]{0,15}고장")
NOT_COMPLAIN = re.compile(r"환불\s*(?:문의|요청|신청)?\s*(?:하는\s*(?:게|건|것이))?[은는이가]?\s*(?:아니|아닙)|환불[^.?!]{0,6}아니라")
CUSTOMER = re.compile(r"-[0-9a-f]{4}$")     # market customers are "이름-xxxx"; other names are shops (B2B), kept out of memory
OTHER_SHOP = re.compile(r"(?:다른|타)\s*(?:가게|상점|매장|판매처|곳)(?:에서|의|에선|에)\s*")
OUR_SHOP = re.compile(r"여기(?:서|에서)|이\s*(?:가게|상점|매장)에서|헤르메스|Hermes\s*Shop|보내주신", re.I)
REFUND_REQUEST = re.compile(r"환불\s*(?:해\s*주|요청|부탁|못\s*받)|(?:구매한|샀던|주문한).{0,35}돌려\s*주")
TERMS = re.compile(r"불량\s*시|(?:불량|고장)\s*(?:일\s*경우|나면|날\s*때)|환불\s*요청\s*(?:방법|절차|조건)")


def complaint_text(text):
    """Keep the buyer's claim about our transaction, including a direct request for refund service."""
    owner, relevant, claimed = None, [], False
    for clause in re.split(r"[.!?。\n]+|[,;]\s*|(?=여기서|이 가게에서|헤르메스|Hermes Shop)", text):
        if OTHER_SHOP.search(clause):
            owner = "other"
            continue
        if OUR_SHOP.search(clause):
            owner = "ours"
        if owner == "other" or not clause.strip() or NOT_COMPLAIN.search(clause) or TERMS.search(clause):
            continue
        relevant.append(clause.strip())
        if REFUND_REQUEST.search(clause):
            claimed = True
        if (owner == "ours" or cm.ORDER.search(clause)) and COMPLAIN.search(clause):
            claimed = True
    return ". ".join(relevant) if claimed else ""


def purchase_history(root, now):
    """Checkpoint our receipts while traversing the public sequence. Publish only a complete window."""
    path = root / ".kit" / "buyer_ledger.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        state = {}
    if not (isinstance(state, dict) and type(state.get("seq")) is int and
            isinstance(state.get("rows"), list) and isinstance(state.get("urls"), list)):
        state = {"seq": 0, "urls": [SHOP_URL], "rows": []}
    tail = market_clock._get("/api/ledger?after=-1")
    if not tail or tail[-1]["seq"] < state["seq"]:
        raise ValueError("공개 원장 최신 번호를 확인할 수 없어 구매 이력 갱신을 보류합니다")
    target = tail[-1]["seq"]
    skew = market_clock.SERVER["skew"]
    if skew is None:
        raise ValueError("시장 시각을 확인할 수 없어 7일 구매 이력 갱신을 보류합니다")
    urls = set(state["urls"])
    fields = ("order", "buyer", "amount", "name", "sku", "unit", "hours_after_sale", "warranty_hours")
    pages = 0
    while state["seq"] < target:
        page = market_clock._get(f"/api/ledger?after={state['seq']}")
        if not page:
            raise ValueError(f"공개 원장이 {state['seq']}에서 끊겼습니다 (조회 목표 {target})")
        for event in page:
            if event["seq"] != state["seq"] + 1:
                raise ValueError(f"공개 원장 누락: {state['seq']} 다음에 {event['seq']}")
            data = event.get("data") or {}
            kind = event["kind"]
            if kind == "join" and data.get("name") == "Hermes Shop" and data.get("url"):
                urls.add(data["url"])
            if (kind in ("settle", "broken") and data.get("buyer") and
                    (data.get("shop") in urls or data.get("shop") == "Hermes Shop")):
                state["rows"].append({"seq": event["seq"], "ts": event["ts"], "kind": kind,
                                      "data": {k: data[k] for k in fields if k in data}})
            state["seq"] = event["seq"]
            if state["seq"] == target:
                break
        pages += 1
        if pages % 20 == 0 or state["seq"] == target:
            state["urls"] = sorted(urls)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
    seen, window = set(), []
    for row in state["rows"]:
        data = row["data"]
        # An order can have both a settle and a warranty event. Older entries may lack order IDs.
        key = (row["kind"], data.get("order") or data.get("unit") or row["seq"])
        if key in seen:
            continue
        seen.add(key)
        at = row["ts"] + skew
        if now - WEEK <= at <= now:
            window.append(dict(row, ts=at))
    window.sort(key=lambda e: (e["ts"], e["seq"]))
    return window, {"from": now - WEEK, "until": now, "through_seq": target, "clock_skew_s": round(skew)}


def run(now=None):
    cache_dir = R / ".kit"
    cache_dir.mkdir(exist_ok=True)
    with (cache_dir / "buyer_ledger.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = time.time() if now is None else now
        history, coverage = purchase_history(R, now)
        return build_profiles(now, history, coverage)


def build_profiles(now, history, coverage):
    b = defaultdict(lambda: {"settles": 0, "skus": [], "spent": 0, "last_bought": None, "asks": 0,
                             "refused": [], "grade_floor": None})
    ev, broken, complaints, amounts, last = defaultdict(list), defaultdict(list), defaultdict(list), {}, {}
    for e in history:
        d = e.get("data") or {}
        if e["kind"] == "broken":
            broken[d["buyer"]].append(dict(d, ts=e["ts"]))
            ev[d["buyer"]].append((e["ts"], "broken", f"{d.get('hours_after_sale', 0):.1f}h"))
        if e["kind"] == "settle":
            p = b[d["buyer"]]
            amounts[d.get("order")] = d.get("amount")
            ev[d["buyer"]].append((e["ts"], "settle", str(d.get("name") or d.get("sku") or "")[:12]))
            last[d["buyer"]] = max(last.get(d["buyer"], 0), e["ts"])
            p["settles"] += 1
            p["spent"] += d.get("amount") or 0
            p["last_bought"] = time.strftime("%m-%d %H:%M", time.localtime(e["ts"]))
            if d.get("sku") and d["sku"] not in p["skus"]:
                p["skus"].append(d["sku"])
    try:
        rows = (R / "customers.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        rows = []
    for raw in rows:
        try:
            r = json.loads(raw)
        except ValueError:
            continue
        who = r.get("claimed_from")
        if not who:
            continue
        p, text = b[who], str(r.get("text") or "")
        p["asks"] += 1
        at = r.get("at") or r.get("ts") or 0
        cos = (r.get("response_data") or {}).get("checkouts") if isinstance(r.get("response_data"), dict) else None
        if isinstance(at, (int, float)) and now - at <= 48 * 3600 and not cos:
            p["missed"] = p.get("missed", 0) + 1      # asked us and left without a checkout
        if isinstance(at, (int, float)) and at:
            claim = complaint_text(text)
            bad = bool(claim)
            kind = "complaint" if bad else ("missed" if not cos else "ask")
            if bad and complaints[who] and at - complaints[who][-1][0] < 6 * 3600:
                kind = "ask"                          # same grievance repeated: kept as a claim, not counted again
            if bad:
                complaints[who].append((at, claim))
            ev[who].append((at, kind, ""))
            p["_last_text"], p["_bad"] = at, bad
        for w in REFUSE.findall(text):
            if w not in p["refused"]:
                p["refused"].append(w)
        f = FLOOR.search(text)
        if f:
            p["grade_floor"] = f.group(1)
    for p in b.values():
        # 11-30 재방문 이벤트: the card promises "다시 오시면 5% 할인". Buyers who came in the last 48 h and left without a
        # checkout (the 11-29/30 time-sale and wrong-item bugs) count as returning, so the handler's own 5% discount (never
        # below its floor) welcomes them back. welcome_back marks who got it without a past purchase.
        p["welcome_back"] = p["settles"] == 0 and p.get("missed", 0) > 0
        p["bought_before"] = p["settles"] > 0 or p["welcome_back"]
        p["refused"] = p["refused"][-6:]
    refunds = refunds_paid()
    for who, p in b.items():
        if not CUSTOMER.search(who):
            p.update(affinity=0.0, open_issue=None, claims=[], mood=None, tier="shop", card="")
            p.pop("_last_text", None), p.pop("_bad", None)
            continue
        e = [x for x in ev[who] if x[1] != "ask"]
        aff = cm.affinity(e, now)
        issue = cm.open_issue(broken[who], refunds, amounts, complaints[who], last.get(who), now)
        seen = max([x[0] for x in ev[who]] or [0])
        p["affinity"] = aff
        p["open_issue"] = issue
        p["claims"] = cm.claims(complaints[who], broken[who], refunds, now)
        p["mood"] = cm.mood(p.pop("_last_text", None), p.pop("_bad", False), now)
        p["tier"] = cm.tier(p["settles"], p["welcome_back"], aff, issue, seen, now)
        p["card"] = cm.card(e, aff, p["tier"], issue)
    out = {"at": time.strftime("%F %H:%M", time.localtime(now)), "purchase_window": coverage,
           "regulars": sum(1 for p in b.values() if p["settles"]),
           "repeat": sum(1 for p in b.values() if p["settles"] >= 2),
           "welcome_back": sum(1 for p in b.values() if p.get("welcome_back")),
           "tiers": {t: sum(1 for p in b.values() if p["tier"] == t) for t in ("regular", "returning", "new", "at_risk", "lost", "shop")},
           "affinity_avg": round(sum(p["affinity"] for p in b.values() if p["tier"] != "shop")
                                 / max(1, sum(p["tier"] != "shop" for p in b.values())), 3),
           "open_issues": [dict(p["open_issue"], buyer=w) for w, p in b.items() if p["open_issue"]],
           "buyers": dict(b)}
    tmp = R / "buyer_profiles.json.tmp"
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(R / "buyer_profiles.json")
    reflect(out, now)
    return out


def refunds_paid():
    """{order: ts} of refunds we sent (pay_guard mode=refund writes the order into pay_log.json)."""
    try:
        rows = json.loads((R / "pay_log.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {r["order"]: r.get("ts", 0) for r in rows if isinstance(r, dict) and r.get("order")
            and r.get("state") == "confirmed" and (r.get("mode") in (None, "refund"))}


def reflect(out, now):
    """Once a day (first tick after the date changes): the day's tiers, mean affinity and who turned at_risk and why.
    Consolidation in the background tick, never in the reply path; the file only grows (no edits, no pruning)."""
    path = R / "ops" / "customer_memory_daily.jsonl"
    day = time.strftime("%F", time.localtime(now))
    try:
        rows = path.read_text(encoding="utf-8").splitlines()
        if rows and json.loads(rows[-1]).get("day") == day:
            return
    except (OSError, ValueError):
        pass
    risk = sorted(((w, p) for w, p in out["buyers"].items() if p["tier"] == "at_risk"), key=lambda x: x[1]["affinity"])
    row = {"day": day, "at": out["at"], "buyers": len(out["buyers"]), "tiers": out["tiers"], "affinity_avg": out["affinity_avg"],
           "open_issues": len(out["open_issues"]),
           "at_risk": [{"buyer": w, "affinity": p["affinity"], "why": (p["open_issue"] or {}).get("kind") or "low affinity"}
                       for w, p in risk[:10]]}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


write = run

if __name__ == "__main__":
    o = run()
    print(o["at"], "buyers", len(o["buyers"]), "regulars", o["regulars"], "repeat", o["repeat"])
