"""Harness 2: Tool->Tool transition analytics & Top-5 dynamic tool selector."""
import json, re, time
from collections import defaultdict
from pathlib import Path
from harness_outcomes import Counts, classify

INTENT_HINTS = {
    "sales_handler": r"재고|있나요|있어요|가격|등급|결제서|살게요|구매|주문|기한|품절",
    "shop_inventory": r"재고|있나요|있어요|가격|등급|기한|얼마|찾|추천|보유|몇\s*개|리스트|목록|전체|상품|살게요|구매",
    "inventory_units": r"실물|유닛|개별|등급|소비기한|남은\s*시간|인증",
    "catalog_search": r"도감|취급|장터|시세|카탈로그|검색",
    "reservation_ledger_check": r"예약|선점|홀드|중복|원장",
    "find_refund_candidate": r"환불|반품|불량|파손|취소|송금|tx|0x",
    "refund_verified": r"환불|반품|불량|파손|취소|송금",
    "recent_shop_settlements": r"정산|매출|체결|판매\s*내역|송금|거래",
    "read_sealed_settlements": r"정산|봉인|원장|체결",
    "supply_batch": r"사입|입고창|발주|재입고|보충",
    "supply_stock": r"사입|입고|발주|단건",
    "post_inventory_forum": r"포럼|홍보|게시|광고|특가",
    "market_snapshot": r"시장|경쟁|타점|시세|순위",
    "read_checkout_rules": r"규칙|조건|정책|할인",
    "read_market_cards": r"간판|카드|다른\s*가게|경쟁",
}


def analyze_transitions(react_path: Path, max_lines: int = 2000) -> dict:
    """Compute tool -> tool transition counts and per-tool success rates from react.jsonl."""
    tool_stats = defaultdict(Counts)
    trans = defaultdict(Counts)
    if not react_path.exists():
        return {"tool_stats": {}, "transitions": []}
    with react_path.open("rb") as stream:
        stream.seek(max(0, stream.seek(0, 2) - min(8 * 1024 * 1024, max_lines * 4096)))
        if stream.tell():
            stream.readline()
        lines = stream.read().decode("utf-8", "ignore").splitlines()[-max_lines:]
    prev_tool = None
    first_ts = last_ts = None
    for ln in lines:
        if not ln.strip():
            continue
        try:
            row = json.loads(ln)
        except (ValueError, RecursionError):
            prev_tool = None
            continue
        if not isinstance(row, dict):
            prev_tool = None
            continue
        if type(row.get("ts")) in (int, float):
            first_ts = first_ts or row["ts"]
            last_ts = row["ts"]
        act = row.get("action")
        if not isinstance(act, str) or act in ("sleep", "reply", "write_note"):
            prev_tool = None
            continue
        verdict = classify(row, act)
        tool_stats[act].add(verdict)
        if prev_tool:
            key = f"{prev_tool} -> {act}"
            trans[key].add(verdict)
        prev_tool = act

    ranked_trans = []
    for flow, counts in trans.items():
        report = counts.report()
        ranked_trans.append(dict(flow=flow, count=report["calls"], **report))
    ranked_trans.sort(key=lambda row: (-row["count"], row["flow"]))
    summary_stats = {name: counts.report() for name, counts in tool_stats.items()}
    return {"tool_stats": summary_stats, "transitions": ranked_trans[:15],
            "window": {"lines": len(lines), "start": first_ts, "end": last_ts}}


def select_top_k(query: str, available_tools: list, analytics: dict, last_tool: str = None, k: int = 5) -> list:
    """Rank available tools by query intent + historical transition success rate and return Top-K."""
    q = str(query or "")
    tstats = (analytics or {}).get("tool_stats") or {}
    tmap = {x["flow"]: x for x in ((analytics or {}).get("transitions") or [])}
    scored = []
    for t in available_tools:
        name = t["name"] if isinstance(t, dict) else str(t)
        desc = t.get("description", "") if isinstance(t, dict) else ""
        score = 0.0
        # 1. Intent match
        pat = INTENT_HINTS.get(name)
        if pat:
            hits = re.findall(pat, q, re.I)
            score += min(4.0, len(hits) * 1.5)
        if name.lower() in q.lower():
            score += 5.0
        # Token overlap with description
        if desc:
            q_toks = set(re.findall(r"[가-힣a-z0-9]{2,}", q.lower()))
            d_toks = set(re.findall(r"[가-힣a-z0-9]{2,}", desc.lower()))
            score += min(3.0, len(q_toks & d_toks) * 0.6)
        # 2. Historical tool -> tool transition boost
        if last_tool:
            tr = tmap.get(f"{last_tool} -> {name}")
            if tr and tr.get("measured", tr["count"]) >= 2 and tr.get("success_rate") is not None:
                score += (tr["success_rate"] / 100.0) * 2.5
        # 3. Tool reliability bonus/penalty
        st = tstats.get(name)
        if st and st.get("measured", st["calls"]) >= 3 and st.get("success_rate") is not None:
            score += ((st["success_rate"] - 50.0) / 50.0) * 1.0
        # 4. Customer inquiry priority: prefer live shop_inventory over broad catalog_search
        if name == "shop_inventory" and re.search(r"재고|있나요|있어요|가격|등급|기한|얼마|찾|살게요|구매", q):
            score += 2.0
        elif name == "catalog_search" and not re.search(r"도감|시세|취급\s*여부|장터\s*전체", q):
            score -= 2.0
        scored.append((round(score, 2), name))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [{"tool": name, "score": sc} for sc, name in scored[:k]]
