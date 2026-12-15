import json
import time

def summary(data, args, now):
    if not data or now - data.get("ts", 0) > 180:
        return "관찰 180초 초과 또는 없음 → look {}"
    seen = set()
    opened = data.get("window_open") and now < (data.get("effective_end") or 0)
    out = ["공급 " + ("열림" if opened else "닫힘") + " · 관찰 " + str(int(now-data["ts"])) + "초 전",
           f"잔고 {data.get('balance','?')} · 예약 {data.get('reservation','없음')}"]
    sku = args.get("sku")
    for row in data.get("stockout_buy", ()):
        if sku and row.get("sku") != sku:
            continue
        code = row["sku"]
        if code in seen:
            continue
        seen.add(code)
        info = (f"{code} {row['grade']} 보유 {row['held']} · 간격 예상 {row['expected_units_before_supply']}개"
                f" · 순마진 {row['estimated_net_margin']:+,} · 수량별 비교 별도 · 판매 간격 {row.get('cash_recovery_hours')}h")
        if not row.get("recoverable_before_end"):
            info += " · 마감 전 회수 미확인"
        elif opened:
            info += ' · 등급 미확정 → buy ' + json.dumps({"mode":"preview","items":[{"sku":code,"qty":1}]},separators=(",",":"))
        out.append(info)
        if len(out)>=5:
            break
    if len(out)==2:
        out.append('품절 후보 0건 · 수요 확인 → stats {"action":"market","sort":"buy"}')
    return "\n".join(out)

def run(args,kit):
    try:
        with open("data/look.json",encoding="utf-8") as f:
            data=json.load(f)
    except (OSError,ValueError):
        data={}
    now=time.time()
    import runpy
    from pathlib import Path
    path=Path("toolsrc/look/logic.py")
    if not path.is_file():
        return "공급 일정 미확인 · 매입 중단"
    view=runpy.run_path(str(path))
    if now>=view["purchase_until"](now):
        return view["supply_footer"](now)+" · 예약·시험 포함 매입 중단 · 진열 확인 → price {}"
    if now>=view["REOPEN_START"]:
        facts=[view["supply_footer"](now),view["reopening_text"]()]
        if args.get("sku") and args["sku"] not in view["REOPEN_SKUS"]:
            return chr(10).join(facts+["요청 품목은 매입 중단"])
        if not data or not 0<=now-data.get("ts",0)<180:
            facts.append("공급 갱신 → look {}")
        facts+=view["reopen_panel"](now,view["latest_inventory_units"]())
        return chr(10).join(facts)
    if data.get("window_open"):
        import runpy
        from pathlib import Path
        path=Path("toolsrc/look/logic.py")
        if path.is_file():
            view=runpy.run_path(str(path))
            opening=(data.get("window") or {}).get("opens_at")
            data["stockout_buy"]=view["fresh_supply_options"](data.get("stockout_buy",[]),opening,now)
            if opening and opening<=now<min(view["PURCHASE_CUTOFF"],data.get("effective_end") or 0):
                recent=[r for r in view["rows"]("data/standing_buy/last_lot.jsonl",131072)
                        if r.get("window")==opening and 0<=now-r.get("ts",0)<120 and now<r.get("expires",0)]
                last=max((r["ts"] for r in recent),default=0)
                ready=view["sellable_units"](view["latest_inventory_units"]() or (),view["read"]("data/reserved.json",{}),now)
                cache=view["learning_snapshot"](now,ready,view["read"]("data/prices.json",{}))
                current=[r for r in recent if r["ts"]==last and (not args.get("sku") or args["sku"]==r["sku"])
                         and (r.get("forecast_version"),r.get("forecast_ts"))==(cache.get("version"),cache.get("ts"))]
                if current:
                    lines=summary(dict(data,stockout_buy=[]),{},now).splitlines()[:2]
                    lines.extend(line for line in view["lot_lines"](current) if not line.startswith("후속시≈"))
                    result="\n".join(lines)
                    if len(result)<=1440:
                        return result
    return summary(data,args,now)
