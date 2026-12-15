"""Harness 1: BDI (Belief, Desire, Intention) extractor & context formatter."""
import json, time
from pathlib import Path


def _tail(path, limit):
    with path.open("rb") as f:
        f.seek(max(0, f.seek(0, 2) - 256 * 1024))
        if f.tell():
            f.readline()
        return f.read().decode("utf-8", "ignore").splitlines()[-limit:]


def extract_bdi(project: Path) -> dict:
    now = int(time.time())
    # Beliefs: live inventory, urgent stock, policy, recent customer & tool observations
    beliefs = {"sampled_at": now, "total_skus": 0, "total_units": 0, "urgent_12h": [], "restock_allowed": None, "goods_units": 0, "goods_limit": 9}
    beliefs["stock_current"] = False
    cat_p = project / "app" / "market-control" / "shop_catalog.json"
    if cat_p.exists():
        try:
            cat = json.loads(cat_p.read_text(encoding="utf-8-sig"))
            if not 0 <= now - cat["generated_at"] <= 90:
                raise ValueError("stale inventory")
            rows = cat.get("rows") or []
            beliefs["total_skus"] = int(cat.get("total_skus") or len({r.get("sku") for r in rows if r.get("sku")}))
            beliefs["total_units"] = int(cat.get("total_units") or sum(int(r.get("available_quantity") or 0) for r in rows))
            for r in rows:
                qty = int(r.get("available_quantity") or 0)
                if qty <= 0:
                    continue
                if r.get("kind") == "goods" or r.get("group") in ("가전", "가구", "생활용품"):
                    beliefs["goods_units"] += int(r.get("quantity", qty))
                hl = r.get("min_hours_left")
                if isinstance(hl, (int, float)) and 0 < hl <= 12:
                    beliefs["urgent_12h"].append({
                        "sku": r.get("sku"), "name": str(r.get("name") or "")[:32],
                        "grade": r.get("grade"), "hours_left": int(round(hl)), "price": r.get("sell_price"),
                    })
            beliefs["stock_current"] = True
            beliefs["stock_at"] = cat["generated_at"]
        except Exception:
            beliefs["urgent_12h"] = []
    pol_p = project / "policy.json"
    if pol_p.exists():
        try:
            pol = json.loads(pol_p.read_text(encoding="utf-8-sig"))
            beliefs["restock_allowed"] = bool(pol.get("allow_restock"))
            beliefs["goods_limit"] = int(pol.get("max_total_goods_units", 9))
            beliefs["cash_floor"] = int(pol.get("cash_floor_credits", 0))
        except Exception:
            pass
    # Recent customer inquiry belief
    talk_p = project / "logs" / "talk.jsonl"
    last_talk = None
    if talk_p.exists():
        try:
            for ln in reversed(_tail(talk_p, 20)):
                if ln.strip():
                    row = json.loads(ln)
                    last_talk = {
                        "buyer": row.get("from"), "age_sec": max(0, now - int(row.get("ts") or now)),
                        "query": str(row.get("text") or "")[:100], "by": row.get("by"),
                    }
                    break
        except Exception:
            pass
    beliefs["last_talk"] = last_talk

    # Gonari independent audit summary (read-only advisory, injected only on idle turns)
    PROTECTED_TOOLS = {"sales_handler", "supply_batch", "supply_stock", "refund_verified", "sync_policy"}
    gonari_audit = {"is_customer_active": False}
    lv_p = project / "logs" / "mind-liveness.json"
    if lv_p.exists():
        try:
            lv = json.loads(lv_p.read_text(encoding="utf-8-sig"))
            gonari_audit["is_customer_active"] = bool(int(lv.get("a2a_active") or 0) > 0)
        except Exception:
            pass
    os_p = project / "app" / "store-presence" / "owner-summary.json"
    if os_p.exists():
        try:
            os_d = json.loads(os_p.read_text(encoding="utf-8-sig"))
            if 0 <= now - int(os_d.get("generated_at") or 0) <= 600:
                gonari_audit["carry_per_hour"] = int(os_d.get("carry") or 0)
                gonari_audit["expired_24h"] = int(os_d.get("expired") or 0)
                gonari_audit["net_24h"] = int(os_d.get("net") or 0)
                costly = os_d.get("costly") or []
                gonari_audit["top_costly"] = [
                    str(c.get("name") or "").replace("[정품] ", "")[:18]
                    for c in costly[:2] if isinstance(c, dict) and c.get("name")
                ]
        except Exception:
            pass
    pr_p = project / "app" / "market-control" / "proposals.json"
    if pr_p.exists():
        try:
            pr_d = json.loads(pr_p.read_text(encoding="utf-8-sig"))
            flagged = ((pr_d.get("harness") or {}).get("linter") or {}).get("flagged") or []
            gonari_audit["refactor_tools"] = [
                str(f.get("tool") or "").split("@", 1)[0]
                for f in flagged
                if isinstance(f, dict) and str(f.get("tool") or "").split("@", 1)[0] not in PROTECTED_TOOLS
            ][:3]
        except Exception:
            pass
    md_p = project / "app" / "store-presence" / "missed-demand.json"
    if md_p.exists():
        try:
            md_d = json.loads(md_p.read_text(encoding="utf-8-sig"))
            if 0 <= now - int(md_d.get("generated_at") or 0) <= 600:
                foods = [f for f in (md_d.get("foods") or []) if isinstance(f, dict)]
                missing_top = sorted(
                    ((int(f.get("not_stocked") or 0) + int(f.get("sold_out") or 0), str(f.get("item") or "")) for f in foods),
                    reverse=True,
                )
                gonari_audit["missed_not_stocked"] = [f"{nm}({cnt})" for cnt, nm in missing_top if cnt >= 2 and nm][:3]
                unmet_top = sorted(
                    ((int(f.get("condition_unmet") or 0), str(f.get("item") or "")) for f in foods
                     if int(f.get("condition_unmet") or 0) > int(f.get("not_stocked") or 0) + int(f.get("sold_out") or 0)),
                    reverse=True,
                )
                gonari_audit["missed_unmet"] = [f"{nm}({cnt})" for cnt, nm in unmet_top if cnt >= 3 and nm][:2]
        except Exception:
            pass
    beliefs["gonari_audit"] = gonari_audit

    # Desires: prioritized goals derived from agent.json + live pressures
    desires = [
        {"priority": 1, "goal": "손님 문의에 정확한 실물·등급·기한·가격 안내 및 유효 결제서 발급"},
        {"priority": 2, "goal": "역마진 방지(24h 이동평균 원가 하한) 및 단골 3% 할인으로 재방문 유지"},
    ]
    if beliefs["urgent_12h"]:
        desires.insert(1, {"priority": 1, "goal": f"12시간 이내 임박 재고 {len(beliefs['urgent_12h'])}종 폐기 전 소진(마감특가·홍보)"})
    if beliefs["stock_current"] and beliefs["goods_units"]:
        desires.append({"priority": 3, "goal": "고가 비식품은 기존 진열분의 보관비와 판매 가능성을 우선 확인하고 추가 매입은 보류"})

    # Intentions: concrete active trajectory from latest react.jsonl + live state
    intentions = []
    react_p = project / "logs" / "react.jsonl"
    if react_p.exists():
        try:
            for ln in reversed(_tail(react_p, 15)):
                if not ln.strip():
                    continue
                r = json.loads(ln)
                act = r.get("action")
                if act and act != "sleep":
                    intentions.append({
                        "action": act,
                        "ts": int(r.get("ts") or 0),
                        "thought": str(r.get("thought") or "")[:140],
                    })
                if len(intentions) >= 3:
                    break
        except Exception:
            pass
    if not intentions:
        intentions.append({"action": "serve_customers", "ts": now, "thought": "신규 손님 문의 대기 및 재고 정합성 유지"})

    return {"schema": 1, "updated_at": now, "belief": beliefs, "desire": desires, "intention": intentions}


def format_bdi_context(bdi: dict) -> str:
    b = bdi.get("belief") or {}
    d = bdi.get("desire") or []
    i = bdi.get("intention") or []
    lines = [
        f"[BDI Belief] 보유 {b.get('total_skus',0)}종/{b.get('total_units',0)}개 · 비식품 {b.get('goods_units',0)}/{b.get('goods_limit',9)} · 임박(<=12h) {len(b.get('urgent_12h') or [])}건",
        "[BDI Desire] " + " / ".join(x.get("goal", "") for x in d[:3]),
        "[BDI Intention] " + " → ".join(x.get("action", "") for x in i[:3]),
        "[BDI Rule] 손님 재고·가격 문의는 catalog_search 대신 항상 shop_inventory로 우리 매장 실재고를 먼저 조회하세요. shop_inventory의 sell_price는 일반 정가이며, 단골 고객은 sales_handler 결제 시 3% 할인이 자동 적용됩니다(이전 안내가가 정가의 약 97%면 가격 불일치가 아니라 정상 단골 할인가). 결제서 발급 시 sales_handler에 sku, grade, quantity(1), task_id를 넘겨 호출하세요.",
    ]
    if not b.get("stock_current"):
        lines[0] = "[BDI Belief] 재고 동기화 지연. 보유량과 등급을 추정하지 말고 실재고 조회 후 답변하세요."
    ga = b.get("gonari_audit") or {}
    if ga and not ga.get("is_customer_active"):
        bits = []
        if "net_24h" in ga:
            costly_txt = f", 고비용: {'·'.join(ga['top_costly'])}" if ga.get("top_costly") else ""
            bits.append(f"24h 순손익 {ga['net_24h']:+,}cr (보관료 {ga.get('carry_per_hour',0):,}cr/h·폐기 {ga.get('expired_24h',0):,}cr{costly_txt})")
        if ga.get("missed_not_stocked"):
            unmet_txt = f" (규격미충족·헛사입주의: {', '.join(ga['missed_unmet'])})" if ga.get("missed_unmet") else ""
            bits.append("내점 미보유 TOP3: " + ", ".join(ga["missed_not_stocked"]) + unmet_txt)
        if ga.get("refactor_tools"):
            bits.append("리팩터링 권고: " + ", ".join(ga["refactor_tools"]))
        bits.append("임박/특가 홍보는 app_say 금지, 반드시 post_inventory_forum으로 게시판 새 글 작성")
        lines.append("[Gonari Audit] " + " · ".join(bits))
    return "\n".join(lines)
