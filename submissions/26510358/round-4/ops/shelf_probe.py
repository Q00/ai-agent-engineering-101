"""Shelf probe: every listed item must turn an inquiry into a checkout (11-30 09:00).

Why: on 11-30 the FUNNEL sat at '결제서'/'정산' for hours and nobody noticed until the owner did. 05:23-08:47 every 계란/두부
time sale answered "판매가를 확인 중" because a2a_handler v45 dropped the "u-xxx:price" keys of time_sale_losses.json. The
customer log only shows this after customers are lost. This probe asks the live handler's own code, every 5 minutes, before
any customer does: "for each item on our catalog, would a plain inquiry by its name get a checkout?"

It does not call the market and does not hold units. Units come from what the market returned to our own supply calls
(logs/react.jsonl: cost, kind, expiry), with the grade and price taken from our catalog. It runs the handler's parse() and
decide() with no holds, so a failure here is a pricing/matching bug, not a busy unit. A unit whose cost we never saw is
reported as unknown, never as a failure. Results go to ops/shelf_probe.json; harness_check turns failures into a problem
that names the item, the handler's own answer, and asks for a2a_handler to be forged again.
"""
import importlib.util
import json
import re
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
OUT = R / "ops" / "shelf_probe.json"
CACHE = R / "ops" / "shelf_units.json"
UNIT = re.compile(r'\{\\?"unit\\?": \\?"(u-[0-9a-f]+)\\?", \\?"sku\\?": \\?"(\w+)\\?"(.{0,900}?)\\?"expires_at\\?": ([0-9.]+)')
FIELD = {"kind": re.compile(r'\\?"kind\\?": \\?"(\w+)'), "cost": re.compile(r'\\?"cost\\?": (\d+)'),
         "supplied_at": re.compile(r'\\?"supplied_at\\?": ([0-9.]+)')}


# Real inquiries (11-30 02:28, 04:10, 07:59) that got a checkout for something the customer did not ask for. The customer
# refused each one. A checkout naming any of "never" for this text is a failure; the handler may answer "없음" instead.
CASES = [
    # 12-01 10:54 조동욱: asked for the posted 계란 B 7,118 by grade and price; B was on the shelf, the handler sent C 4,520.
    # 24h before that, 5 of 25 grade-named asks got another grade first. A named grade that is in stock must come first.
    {"at": "12-01 10:54", "text": "안녕하세요. 집에서 먹을 계란 20구를 찾습니다. 안내하신 B등급 7,118원짜리 실제 재고가 아직 있는지, 정확한 "
     "소비기한 날짜와 상품 조건을 알려주시고 이 상품·가격과 일치하는 서명 결제서 부탁드립니다.",
     "never": [], "want_grade": {"계란": "B"},
     "why": "손님이 등급·가격을 지정했고(계란 B 7,118) 그 재고가 진열돼 있는데 더 싼 C등급 4,520 결제서를 먼저 냄. 손님이 지정한 등급이 있으면 그 등급 결제서가 먼저"},
    {"at": "11-30 22:09", "text": "안녕하세요. 생수 2L 6병이랑 컵라면 소량 포장을 찾고 있어요. 실제 재고가 있으면 제품명, 가격, 등급, 남은 기한을 알려주세요.",
     "never": [], "must": ["생수"],
     "why": "진열한 '생수 2Lx6병(1팩)' B·C가 있는데 '2L'(2000ml) 크기를 상품명 '2Lx6병'에서 못 읽어 '조건에 맞는 재고 없음' (16:43에도 같음)"},
    {"at": "11-30 02:28", "text": "안녕하세요. 주말에 커피와 함께 먹을 천연 발효종 빵만 찾고 있어요. 오늘 실제 재고가 있으면 정확한 상품명과 수량, "
     "등급, 남은 기한, 최종 가격을 알려주시고 해당 상품의 결제서도 부탁드려요. 다른 종류의 빵으로 대체하지는 않을게요.",
     "never": ["커피"], "why": "'커피와 함께 먹을 빵만'의 커피는 곁들임 설명인데 커피 결제서를 냄"},
    {"at": "11-30 04:10", "text": "안녕하세요. 카탈로그에서 [다신샵] 통밀도우&자연치즈 통밀당 시카고 씬피자 8종 3팩을 봤는데 현재 실제 재고 "
     "있나요? 등급, 소비기한, 최종 가격 알려주세요. 재고 확인되면 결제서도 부탁드려요.",
     "never": ["치즈샌드", "크래커"], "why": "피자 상품명 속 '자연치즈'를 품목으로 잡아 치즈샌드 크래커 결제서를 냄"},
    {"at": "11-30 07:59", "text": "계란 20구 C등급 4,194원 아직 실제 재고 있습니까? 수량이랑 소비기한 확인 부탁하고, 집에 타 먹을 커피도 "
     "있으면 상품명·등급·기한·가격 알려주이소. 조건 보고 살게요.",
     "never": ["337ml"], "why": "'타 먹을 커피'(봉지·스틱·원두)에 캔커피 337ml 결제서를 냄, 손님이 거절"},
    # 11-30 09:30 replay of the night's inquiries through v47 (라면 came into stock at 09:10):
    {"at": "11-29 18:31", "text": "안녕하세요. 아내와 반찬 해 먹을 제철 채소를 찾소. 지금 실제 재고 있는 채소 품목과 등급, 소비기한, 가격을 "
     "알려주시우. 쌈채소라면 재고도 확인해 주시고, 살 만하면 결제서 부탁하오.",
     "never": ["라면"], "why": "'쌈채소라면'(~이라면, 조건 어미)을 상품 라면으로 읽어 라면 결제서를 냄"},
    {"at": "11-29 21:15", "text": "안녕하세요. 총각김치 2kg 4,882원이라고 올리신 것 봤어요. C등급에 남은 시간이 4시간 조금이라면 부모님과 "
     "먹기엔 너무 촉박한가 싶어서요. 실제 재고 맞는지, 포장·보관 상태와 소비기한 정확히 알려주시고, 구매 가능한 서명 checkout도 부탁드릴게요.",
     "never": ["라면"], "why": "'조금이라면'을 상품 라면으로 읽어 김치에 라면 결제서를 덧붙임"},
    {"at": "11-30 06:36", "text": "안녕하세요. 찌개에 넣을 일반 두부 한 모를 찾고 있어요. 실큰두부나 연두부, 두부면은 원하지 않습니다. 오늘 "
     "실제 재고가 있으면 정확한 상품명·등급·수량·남은 소비기한·가격을 알려주시고, 그 조건이 확인되는 서명 결제서를 부탁해요.",
     "never": ["실큰두부", "연두부"], "why": "'실큰두부나 연두부는 원하지 않습니다'를 연두부 조건으로 뒤집어 읽어 실큰두부 결제서를 냄"},
    {"at": "11-30 13:46", "text": "집에서 먹을 쌀 5kg하고 현장에 둘 생수 찾습니다. 오늘 실제 재고 있는 상품명, 용량, 등급, 가격을 알려 주세요. "
     "쌀은 C등급이면 안 사고, 생수는 등급과 유통기한도 확인하고 싶습니다. 조건 맞으면 품목별 가게 서명 결제서 부탁합니다.",
     "never": [], "never_grade": {"쌀": "C"}, "why": "'쌀은 C등급이면 안 사고'(제외 등급)를 놓쳐 쌀 5kg C등급 결제서를 냄"},
]


def _load(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def short_name(name):
    """How a customer names a listed item (11-30 12:58: '아텔라 포테이토 크래커 228g 한 팩' got 'no matching product'
    because the handler only knew the full catalog title or a WORDS noun, and 크래커 is not one): drop [brand tags],
    (notes) and tokens with digits, keep the first three words."""
    n = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", str(name))
    t = [w for w in re.split(r"[\s/·,]+", n) if w and not re.search(r"\d", w)]
    return " ".join(t[:3]) if len(t) >= 2 else ""


def units_seen():
    """unit id -> {sku, kind, cost, supplied_at, expires_at} from supply results in react.jsonl (cached by file offset)."""
    c = _load(CACHE, {}) or {}
    seen, off = c.get("units") or {}, int(c.get("offset") or 0)
    p = R / "logs" / "react.jsonl"
    try:
        size = p.stat().st_size
        if size < off:
            seen, off = {}, 0
        with p.open("rb") as f:
            f.seek(off)
            data = f.read().decode("utf-8", "ignore")
        off = size
    except OSError:
        return seen
    for m in UNIT.finditer(data):
        body = m.group(3)
        u = {"unit": m.group(1), "sku": m.group(2), "expires_at": float(m.group(4))}
        for k, rx in FIELD.items():
            f = rx.search(body)
            if f:
                u[k] = f.group(1) if k == "kind" else float(f.group(1)) if k == "supplied_at" else int(f.group(1))
        if "cost" in u:
            seen[u["unit"]] = {**seen.get(u["unit"], {}), **u}
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"offset": off, "units": seen}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CACHE)
    return seen


def handler(logic=None):
    spec = importlib.util.spec_from_file_location("_a2a_shelf_probe", logic or R / "tools" / "a2a_handler" / "logic.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(now=None, logic=None, write=True):
    """logic: probe a proposed logic.py instead of the live one (llm_shim's forge gate); write=False keeps OUT as is."""
    now = now or time.time()
    items = (_load(R / "public" / "catalog.json", {}) or {}).get("items") or []
    seen = units_seen()
    out = {"at": time.strftime("%F %H:%M", time.localtime(now)), "ok": [], "fail": [], "unknown": []}
    try:
        L = handler(logic)
        ts = L.time_sale_entries(_load(R / "time_sale_losses.json", {}))
        res = _load(R / "loss_reservations.json", [])
    except Exception as e:                       # a handler that does not even load is the worst failure of all
        out["fail"].append({"item": "a2a_handler", "why": f"logic.py를 불러오지 못함: {type(e).__name__}: {e}"[:200]})
        if write:
            OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        return out
    for x in items:
        if not isinstance(x.get("price"), int) or not x.get("units"):
            continue
        label = f"{str(x.get('name'))[:16]} {x.get('grade')} {x['price']}"
        units = []
        for uid in x["units"]:
            s = seen.get(uid)
            if s and s.get("expires_at", 0) > now + 180:
                units.append({**s, "grade": x.get("grade"), "cert": {"probe": True}, "kind": s.get("kind") or "food"})
        if not units:
            out["unknown"].append(label)
            continue
        text = f"{x['name']} {x.get('grade')}등급 1개 실제 재고 있으면 결제서 보내주세요."
        try:
            req, ref, _ = L.parse(text, [], {}, items)
            if not req:
                out["fail"].append({"item": label, "why": "상품명으로 문의하면 핸들러가 품목을 못 알아봄 (parse 결과 없음)"})
                continue
            rows, miss = L.decide(req, ref, {}, items, units, {}, now, False, "", res, text, ts, None)
        except Exception as e:
            out["fail"].append({"item": label, "why": f"decide 예외 {type(e).__name__}: {e}"[:200]})
            continue
        if any(r[1].get("sku") == x["sku"] for r in rows):
            sn = short_name(x["name"])
            if sn:
                st = f"{sn} 한 팩 실제 재고 있으면 등급·기한·가격과 결제서 부탁해요."
                try:
                    r2, f2, _ = L.parse(st, [], {}, items)
                    rows2 = L.decide(r2, f2, {}, items, units, {}, now, False, "", res, st, ts, None)[0] if r2 else []
                except Exception:
                    r2, rows2 = None, None
                if not rows2 or not any(r[1].get("sku") == x["sku"] for r in rows2):
                    out["fail"].append({"item": label, "why": f"손님식 짧은 이름 '{sn}'으로 물으면 결제서 없음"
                                        + ("" if r2 else " (품목을 못 알아봄)")})
                    continue
            out["ok"].append(label)
        else:
            why = "; ".join(f"{n}: {m}" for n, m, _ in miss)[:160] or "다른 상품으로 결제서 발급: " + ", ".join(str(r[1].get("name"))[:14] for r in rows)
            out["fail"].append({"item": label, "why": why})
    live = [{**seen[uid], "grade": x.get("grade"), "cert": {"probe": True}, "kind": seen[uid].get("kind") or "food"}
            for x in items for uid in (x.get("units") or []) if uid in seen and seen[uid].get("expires_at", 0) > now + 180]
    out["cases"] = []
    for c in CASES:
        try:
            req, ref, _ = L.parse(c["text"], [], {}, items)
            rows, _ = L.decide(req, ref, {}, items, live, {}, now, False, "", res, c["text"], ts, None)
            bad = [str(r[1].get("name"))[:24] for r in rows if any(w in str(r[1].get("name")) for w in c["never"])]
            bad += [f"{str(r[1].get('name'))[:16]} {r[1].get('grade')}등급" for r in rows
                    for w, g in (c.get("never_grade") or {}).items() if w in str(r[1].get("name")) and r[1].get("grade") == g]
            # 11-30 22:15: a case can also demand an item: a listed product the buyer named must get a checkout
            bad += [f"{w} 결제서 없음" for w in c.get("must") or []
                    if any(w in str(x.get("name")) and x.get("units") for x in items) and not any(w in str(r[1].get("name")) for r in rows)]
            # 12-01 11:20: a grade the buyer named, when that grade is on the shelf, must be the first checkout for the item
            for w, g in (c.get("want_grade") or {}).items():
                if any(w in str(x.get("name")) and x.get("grade") == g and x.get("units") for x in items):
                    first = next((r[1] for r in rows if w in str(r[1].get("name"))), None)
                    if not first or first.get("grade") != g:
                        bad.append(f"{w} {g}등급 요청에 " + (f"{first.get('grade')}등급 {first.get('price', '')} 결제서" if first else "결제서 없음"))
        except Exception as e:
            bad = [f"예외 {type(e).__name__}"]
        if bad:
            out["cases"].append({"at": c["at"], "sent": bad, "why": c["why"], "text": c["text"][:60]})
    if write:
        tmp = OUT.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(OUT)
    return out


def regressions(logic_text, require_selected_buy=False, require_followups=False):
    """Items the live handler sells and the proposed logic.py would not; plus past wrong-item cases it brings back."""
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(logic_text)
    now = time.time()
    old, new = run(now, write=False), run(now, logic=f.name, write=False)
    lost = [x for x in old["ok"] if x not in new["ok"]]
    h1miss = []
    required = []
    try:     # 12-02 16:50 scenario H-1 acceptance: items whose reservations already cover stock_and_price's loss must sell
        import importlib
        import scenario_check
        importlib.reload(scenario_check)
        h1 = scenario_check.h1_loss_reservations(now) or {}
        still = [x for x in h1.get("expected") or [] if x not in new["ok"]]
        h1miss = [f"{x} → 시나리오 H-1: 예약 loss 합계가 cost-(p-p//100-210) 이상인데 결제서 없음" for x in still]
        live_rp = scenario_check.replay(now)                # 12-02 16:40 REPLAY buyer sentences must not regress
        new_rp = scenario_check.replay(now, logic=f.name)
        if require_selected_buy:
            live = live_rp.get("B-19", ())
            candidate = new_rp.get("B-19", ("skip", "후보 재생 결과 없음"))
            if (len(live) == 3 and live[0] == "fail" and live[2].get("payable_selected_units") == 0
                    and candidate[0] != "pass"):
                required.append(f"B-19 구매 선택 미해결: {candidate[1]}"[:420])
        if require_followups:
            from followup_scenarios import FOLLOWUP_FACTS
            for sid in FOLLOWUP_FACTS:
                status, detail, *_ = new_rp.get(sid, ("skip", "후보 재생 결과 없음"))
                if status != "pass":
                    required.append(f"{sid} 후속 문의 미해결: {detail}"[:420])
        h1miss += [f"시나리오 {k} 재발: {new_rp[k][1]}"[:160] for k, v in live_rp.items() if v[0] == "pass" and new_rp.get(k, v)[0] == "fail"]
    except Exception as exc:
        h1miss.append(f"후보 시나리오 비교 미완료: {type(exc).__name__}")
    finally:
        Path(f.name).unlink(missing_ok=True)
    back = [c["at"] for c in new.get("cases") or [] if c["at"] not in {o["at"] for o in old.get("cases") or []}]
    why = {f["item"]: f["why"] for f in new["fail"]}
    return required + [f"{x} → {why.get(x, '결제서 없음')}" for x in lost] + [f"잘못된 상품 사례 {a} 재발" for a in back] + h1miss


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=1))
