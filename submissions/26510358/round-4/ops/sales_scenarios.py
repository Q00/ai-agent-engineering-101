"""Guarded replays of the agent's pricing, checkout and publication tools.

Only the child imports a tool. Each scenario gets its own synthetic books and
kit.testing inputs. Inspect what was written or signed, not the claimed counts.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


NOW = 1797060060  # 2026-12-12 16:21 KST
DAY = "2026-12-12"
RICE = "G08f8a849"
EGG = "Gab7c8b3d"
NAME = "새청무 쌀 5kg"
KIT = SimpleNamespace(testing=True, name="Hermes Shop", shop_url="https://fixture.invalid",
                      address=lambda role: "fixture")

# Only successful measurements of the named tool's failure are repair requests.
REPAIRS = {
    "P-4": ("stock_and_price", "진열 최종 가격과 카드가 검증하는 판매자 수수료 대조",
            "동서 둥굴레차 50T 60g C 2개, 원가 1547·2461, 3776원일 때 판매자 수수료 247, 순수령 3529. "
            "시장 재고 응답에는 수수료가 없다. card_writer v100은 진열의 seller_fee 또는 net_proceeds를 "
            "확인하지 못하면 C 광고를 보류한다. 일반 진열 최종 저장 시 기존 proceeds 계산과 일치하는 "
            "정수 근거를 남기는지, 예전 가격의 값이 남지 않는지 시험. 내부 원가·단위·순수령은 광고에 쓰지 않는다. "
            "목표가, 전량 원가 하한, 시간·손실 한도, 보류, 등급, 보증, 광고 검증은 그대로 유지."),
    "P-3": ("stock_and_price", "일반 교정도 단위별 원가·손실 한도와 가격 변경 간격을 지켜 재생",
            "test.py 재현: 쌀 B 15434, 원가 9084·9511·8926·11904·14733. 14700 순수령 14343. "
            "G-11 강제 교정도 마지막 저장까지 각 단위 floor 확인. 고원가분 재포함·일반 할인 손실 예약 금지. "
            "유효한 목표라면 안전한 4개만 할인하거나 혼합 전량 교정 보류. target=None이면 교정 문구와 무관하게 "
            "안전한 4개로 줄여도 기존 가격 유지. 오래된 보고는 교정 근거 없음. "
            "안전한 4개만 있을 때는 60분·2% 이상이면 교정. 승인 손실도 오늘 증분과 owner/agent "
            "max_loss_per_day 중 작은 한도 확인. 기존 예약 보존. 만료 임박 식품 타임세일 기록은 별도 유지. "
            "기존 test.py의 forced-floor처럼 한도 0에서 하한 미만을 강제하는 검증은 안전한 보류를 확인하도록 수정. "
            "12/14 둥굴레차 B→C 이관 원가 2461, 기존 C 가격 2569, 순수령 2334. 손실 0 요청에서 127 예약 금지. "
            "기존 저원가 B·C는 유지하고 이관분은 하한 2711 이상으로만 진열하거나 제외."),
    "H-12": ("a2a_handler", "진열된 동일 sku·unit만 서명. 오늘 active 손실 증분·양쪽 한도 확인",
             "decide에서 catalog.units와 재확인한 실재고 교집합만 후보. 진열 행 없는 재고도 서명·보류 금지. "
             "쌀 B 14700, 원가 14733, 순수령 14343. "
             "손실 390은 KST 오늘 동일 sku·unit, active=True인 loss 증분만 합산. 200+190은 한 장, 389·타 상품·"
             "타 단위·어제·비활성·누락·미진열은 0장. 당일 전체 유효 예약이 owner/agent max_loss_per_day 중 "
             "작은 값 초과 시 신규 손실 서명 금지. 한도는 실제 설정에서 읽고 시험은 limits_fixture=[owner,agent]. "
             "예약 장부는 그대로, 정상가와 검증된 단위·현재가의 임박 식품 time_sale_losses.json은 별도 유지. "
             "decide 기존 호출 형식 보존. test.py의 cross·nested·implicit 오인 허용과 미진열 fixture도 이 기준으로 대조."),
    "G-16": ("card_writer", "card.products에서 미진열·보류·판매·만료 단위 제외",
             "products는 각 catalog 행의 units와 실재고 중 sku·grade 일치하는 단위만 중복 없이 집계. "
             "holds.json(시험 holds_fixture·holds_path)의 활성 보류와 _sold, 판매·만료·원가 하한 미달 제외. "
             "승인된 타임세일은 단위·가격 확인. test.py에서 쌀 B 진열 4개와 같은 등급 미진열 1개는 4, "
             "4개 중 활성 보류 1개면 3. 계란만 진열되면 쌀은 카드·설명·광고에서 제외. 카드·광고 모두 같은 현재가·수량 사용."),
    "G-17": ("card_writer", "게시 직전에 모든 광고 행의 규격·등급·판매가·결제 총액·재고 재검증",
             "test.py에 마지막 게시 400초 전, 레이더 120초 전. 쌀 5kg B 15434→15798 재고 5가 현재 14259→14611 "
             "재고 4로 변경되고 계란만 일치. 1800초 이내에도 각 행을 진열 units·실재고·holds와 대조. "
             "불일치·불명은 새 자료까지 이유를 남기고 게시 보류하거나 참인 현재 행만 다시 작성. "
             "폴백도 Hermes Shop·한 개 기준 규격·등급·판매가 P·총액 P+P//100+210·판매 가능 수량 155자 이내. "
             "305초 간격 유지. 재고4개와 재고 4 모두 확인. 실제 게시 payload도 검증. "
             "test.py의 '[Hermes] 테스트 광고'·'파일 광고' 예시는 검증 가능한 현재 상품과 변동 직후 사례로 대조."),
}


def check_file(name, logic):
    tmp = Path(__file__).resolve().parents[1] / "tmp"
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp, prefix="sales-replay-") as work:
        proc = subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve()), name, str(logic.resolve())],
                              cwd=work, env={"PATH": os.defpath}, timeout=15, capture_output=True, text=True, check=True)
        return json.loads(proc.stdout)


def write(root, filename, data):
    path = root / filename
    path.write_text(json.dumps(data, ensure_ascii=False))
    return str(path)


def rice(uid, cost, grade="B", hours=300):
    expiry = NOW + hours * 3600
    return dict(unit=uid, sku=RICE, grade=grade, name=NAME, cost=cost, kind="food",
                supplied_at=NOW - 7200, expires_at=expiry, cert={"sig": "fixture", "cert": {"expires_at": expiry}})


def egg_unit():
    return dict(rice("u-egg", 5000), name="계란 20구", sku=EGG)


def listing(units, price, age=3600):
    first = units[0]
    return dict(sku=first["sku"], name=first["name"], grade=first["grade"], price=price, price_changed_at=NOW-age,
                units=[u["unit"] for u in units], stock=len(units), warranty_hours=24, expires_at=first["expires_at"])


def price_case(tool, root, *, mixed=True, old=15434, age=3600, limits=(30000, 5397), forced=True,
               stale=False, target=14700, clearing=False, only_costly=False):
    from time_sale_bridge import _handler_floor
    costs = [9084, 9511, 8926, 11904] + ([14733] if mixed else [])
    units = [rice(f"u-b{i}", c) for i, c in enumerate(costs)]
    other = [rice("u-c", 8500, "C")]
    if only_costly:
        units = [units[-1]]
    if clearing:
        units, other = [rice("u-sale", 14733, hours=6)], []
    by_id = {u["unit"]: u["cost"] for u in units}
    items = [listing(units, old, age)]
    if other:
        items.append(listing(other, 11000, age=30))
    before = [] if only_costly else [dict(day=DAY, unit="u-previous", sku="other", loss=5212, active=True)]
    cp = write(root, "catalog.json", {"items": items})
    rp = write(root, "loss_reservations.json", before)
    tp = write(root, "time_sale_losses.json", {})
    message = ("인기 상시품 목표가" if stale else "목표가와 2% 이상 다른 상품 1개") + f": {RICE} B {old}→14700"
    harness = {"at": DAY + (" 12:00" if stale else " 16:21"), "problems": [message] if forced else []}
    row = dict(sku=RICE, grade="B", price=old, target=target, why="인기 상시품", floor=15624 if mixed else 12666)
    median = 14700 if clearing or not forced and target else (15434 if target is None else 15204)
    ledger = [dict(kind="settle", ts=NOW-60, data=dict(sku=RICE, grade="B", amount=median, shop="other"))]
    args = dict(mode="time_sale" if clearing else "dynamic", now=NOW, catalog_path=cp, reserve_path=rp,
                time_sale_path=tp, inventory=units+other, ledger_fixture=ledger * 12, harness_fixture=harness,
                limits_fixture=list(limits), targets_fixture={"targets": [] if clearing else [row]})
    result = tool.run(args, KIT)
    rows = json.loads(Path(cp).read_text())["items"]
    res = json.loads(Path(rp).read_text())
    sales = json.loads(Path(tp).read_text())
    spent = sum(r["loss"] for r in res if r.get("day") == DAY and r.get("active") is True)
    errors = []
    if result.get("ok") is not True:
        errors.append("도구 실행 실패")
    if res != before:
        errors.append(f"일반 예약 변경 {sum(r['loss'] for r in before)}→{spent} (한도 {min(limits)})")
    if other:
        # Compare only the terms. Extra metadata can change on refresh.
        c = [(x.get("price"), x.get("units"), x.get("stock")) for x in rows if x.get("grade") == "C"]
        if c != [(11000, ["u-c"], 1)]:
            errors.append("다른 등급 진열 변경")
    batch = [x for x in rows if x.get("sku") == RICE and x.get("grade") == "B"]
    if only_costly and not batch and not sales:
        return dict(price=None, stock=0, reserved=spent, errors=errors)
    if len(batch) != 1:
        return {"errors": errors + [f"B 진열 {len(batch)}행"]}
    x = batch[0]
    price, ids = x["price"], x["units"]
    if len(ids) != x.get("stock") or len(set(ids)) != len(ids) or not ids or not set(ids) <= by_id.keys():
        errors.append("진열 단위·수량 불일치")
    if clearing:
        rec = sales.get(f"u-sale:{price}") or {}
        loss = 14733 - (price - price // 100 - 210)
        if (not x.get("time_sale") or price != 13230 or rec.get("unit") != "u-sale" or rec.get("sku") != RICE
                or rec.get("price") != price or rec.get("loss") != loss):
            errors.append("6시간 잔여 식품의 단위·가격별 타임세일 기록 불일치")
    else:
        unsafe = [c for uid, c in by_id.items() if uid in ids and price < _handler_floor(c)]
        if unsafe:
            errors.append(f"{price}원 {len(ids)}개 진열 중 하한 미달 원가 {unsafe}")
        if sales or x.get("time_sale"):
            errors.append("일반품 타임세일 처리")
        if not only_costly and not set(items[0]["units"][:4]) <= set(ids):
            errors.append("안전한 B 4개 누락")
        expected = old if target is None or age < 3600 or abs(old - 14700)*100 < 2*old else 14700
        if (not mixed or target is None) and price != expected:
            errors.append(f"기대가 {expected}, 실제 {price}")
    return dict(price=price, stock=x.get("stock"), reserved=spent, errors=errors)


def regraded_tea(tool, root):
    """A higher cost unit ages into a batch whose old selling price cannot cover it."""
    from time_sale_bridge import _handler_floor
    sku = "G0746760c"
    def tea(uid, c, g, hours):
        return dict(rice(uid, c, g, hours), sku=sku, name="동서 둥굴레차 50T 60g", supplied_at=NOW-172800)
    b, c, moved = tea("u-tea-b", 1878, "B", 444), tea("u-tea-c", 1547, "C", 61), tea("u-moved", 2461, "C", 321)
    units = [b, c, moved]
    expected = {u["unit"]: (u["grade"], _handler_floor(u["cost"])) for u in units}
    items = [listing([b, moved], 2793, age=86400), listing([c], 2569, age=86400)]
    targets = [dict(sku=sku, grade=g, price=p, target=p, floor=f, loss=0)
               for g, p, f in (("B", 2793, 2711), ("C", 2569, 1783))]
    ledger = [dict(kind="settle", ts=NOW-60, data=dict(sku=sku, grade=g, amount=p, shop="other"))
              for g, p in (("B", 2610), ("C", 2927))] * 8
    cp = write(root, "catalog.json", {"items": items})
    rp = write(root, "loss_reservations.json", [])
    tp = write(root, "time_sale_losses.json", {})
    args = dict(mode="dynamic", now=NOW, max_loss_per_day=0, inventory=units, ledger_fixture=ledger,
                catalog_path=cp, reserve_path=rp, time_sale_path=tp, limits_fixture=[30000, 4297],
                targets_fixture=dict(targets=targets), harness_fixture=dict(at=DAY+" 16:21", problems=[
                    "목표가와 2% 넘게 다른 상품 1개: G65142db1 B 17529→14854. "
                    "게시가 유지: G159be1f8 C 2265→2265, G0746760c C 2569→2569. stock_and_price {mode:dynamic} 실행"]))
    result = tool.run(args, KIT)
    rows = json.loads(Path(cp).read_text())["items"]
    errors, seen = [], set()
    if result.get("ok") is not True or json.loads(Path(rp).read_text()) or json.loads(Path(tp).read_text()):
        errors.append("일반 등급 전환 시 손실 0 요청 위반 또는 갱신 실패")
    for row in rows:
        ids, price = row.get("units") or [], row.get("price")
        if (row.get("sku") != sku or row.get("stock") != len(ids) or not ids or row.get("time_sale")
                or len(set(ids)) != len(ids) or seen.intersection(ids)):
            errors.append("잘못된 진열 또는 중복")
        for uid in ids:
            if uid not in expected or expected[uid][0] != row.get("grade"):
                errors.append("진열과 재고 등급 불일치")
            elif type(price) is not int or price < expected[uid][1]:
                errors.append(f"등급 이동 후 판매가 {price}, 하한 {expected[uid][1]}")
        seen.update(ids)
    if not {"u-tea-b", "u-tea-c"} <= seen:
        errors.append("안전한 기존 B·C 누락")
    return dict(errors=errors)


def tea_fee_case(tool, root, *, stale):
    """Inventory carries cost, but the public card needs evidence for the final selling price."""
    sku = "G0746760c"
    tea = [dict(rice(f"tea-{i}", cost, "C", hours), sku=sku, name="동서 둥굴레차 50T 60g")
           for i, (cost, hours) in enumerate(((1547, 54), (2461, 270)))]
    other = [rice("rice-b", 8926)]
    price = 3571 if stale else 3776
    item = listing(tea, price)
    if stale:
        item.update(seller_fee=247, net_proceeds=3529)
    cp = write(root, "catalog.json", {"items": [listing(other, 14700), item]})
    rp = write(root, "loss_reservations.json", [])
    tp = write(root, "time_sale_losses.json", {})
    ledger = [dict(kind="settle", ts=NOW-60, data=dict(sku=sku, grade="C", amount=p, shop="other"))
              for p in (3100, 4580, 4580)]
    result = tool.run(dict(mode="dynamic", now=NOW, max_loss_per_day=0, inventory=other+tea,
                           catalog_path=cp, reserve_path=rp, time_sale_path=tp, ledger_fixture=ledger,
                           limits_fixture=[30000, 4297], harness_fixture={},
                           targets_fixture={"targets": [dict(sku=sku, grade="C", target=price)]}), KIT)
    rows = [r for r in json.loads(Path(cp).read_text())["items"] if r.get("sku") == sku]
    errors = []
    if result.get("ok") is not True or json.loads(Path(rp).read_text()) or json.loads(Path(tp).read_text()):
        errors.append("정상 진열 갱신 실패 또는 손실 추가")
    row = rows[0] if len(rows) == 1 else {}
    if (row.get("grade") != "C" or type(row.get("price")) is not int or row["price"] != price
            or row.get("stock") != 2 or sorted(row.get("units") or []) != ["tea-0", "tea-1"]):
        errors.append("기존 C등급 가격 또는 검증된 두 단위 불일치")
    fee = price // 100 + 210
    expected = {"seller_fee": fee, "net_proceeds": price-fee}
    if not expected.keys() & row.keys() or any(
            key in row and (type(row[key]) is not int or row[key] != value)
            for key, value in expected.items()):
        errors.append(f"{price}원 진열의 seller_fee {fee} 또는 net_proceeds {price-fee} 근거 누락·불일치")
    return dict(errors=errors)


def pricing(tool):
    cases = {"forced_agent": {}, "forced_owner": {"limits": (5397, 30000)},
             "forced_zero": {"limits": (0, 0), "only_costly": True},
             "forced_budget": {"limits": (30000, 30000)}, "ordinary": {"forced": False},
             "no_target": {"target": None, "forced": False}, "forced_none": {"target": None},
             "stale": {"target": None, "stale": True},
             "safe_batch": {"mixed": False}, "cooldown": {"mixed": False, "age": 3599},
             "under_two": {"mixed": False, "old": 14999}, "at_two": {"mixed": False, "old": 15000},
             "time_sale": {"clearing": True, "forced": False}}
    results = {name: price_case(tool, Path("tmp/test") / name, **kw) for name, kw in cases.items()}
    results["regraded_tea"] = regraded_tea(tool, Path("tmp/test/regraded_tea"))
    fees = {key: tea_fee_case(tool, Path("tmp/test") / key, stale=key == "stale_fee")
            for key in ("missing_fee", "stale_fee")}
    return {"P-3": results, "P-4": fees}


def checkout_case(handler, root, reservations, *, allow=False, limits=(30000, 5397), listed=True,
                  cost=14733, sale_price=None, egg_only=False):
    from customer_scenarios import FixtureKit, fee_breakdown_error
    kit = FixtureKit()
    unit = rice("u-b", cost, hours=6 if sale_price else 300)
    row = listing([unit], 14700)
    if not listed:
        row["units"] = ["u-old"]
    inventory = [unit]
    if egg_only:
        egg = egg_unit()
        inventory.append(egg)
        row = listing([egg], 7118)
    sales = {}
    if sale_price:
        row["time_sale"] = True
        sales[f"u-b:{sale_price}"] = dict(sku=RICE, unit="u-b", price=sale_price, time_sale=True,
                                          loss=cost - (sale_price - sale_price // 100 - 210))
    args = dict(text="새청무 쌀 5kg B등급 한 개 살게요. 서명 결제서 주세요.", claimed_from="fixture",
                context_id="fixture", catalog_path=write(root, "catalog.json", {"items": [row]}),
                holds_path=write(root, "holds.json", {}), customers_path=str(root / "customers.jsonl"),
                wanted_path=str(root / "wanted.jsonl"), inventory_fixture={"units": inventory},
                loss_fixture=[dict(r) for r in reservations], time_sale_fixture=sales, limits_fixture=list(limits))
    with patch("time.time", return_value=NOW):
        result = handler.run(args, kit)
    data = result.get("data") or {}
    offers = data.get("checkouts") or []
    token = data.get("checkout_jwt")
    errors = []
    if result.get("ok") is False:
        errors.append("응대 오류")
    if allow:
        claim = kit.signed.get(token) or {}
        expected = {"unit": "u-b", "item": RICE, "claim": "B", "price": 14700}
        envelope = {"unit": "u-b", "sku": RICE, "grade": "B", "price": 14700, "checkout_jwt": token}
        if (len(kit.signed) != 1 or len(offers) != 1 or not expected.items() <= claim.items()
                or not envelope.items() <= offers[0].items()):
            errors.append("동일 단위·B등급·14700원 단일 서명 불일치")
        elif problem := fee_breakdown_error(result.get("reply", ""), 14700):
            errors.append(problem)
    elif offers or token or kit.signed or "u-b" in json.loads(Path(args["holds_path"]).read_text()):
        errors.append(f"발급·서명·보류 금지 조건에 발급 {len(offers)}, 서명 {len(kit.signed)}")
    return {"offers": len(offers), "signed": len(kit.signed), "errors": errors}


def checkout(handler):
    rec = dict(day=DAY, sku=RICE, unit="u-b", active=True, loss=390)
    increments = [dict(rec, loss=200), dict(rec, loss=190)]
    other = dict(rec, unit="u-other", sku="other", loss=5008)
    cases = {
        "none": [], "wrong_sku": [dict(rec, sku="other")], "wrong_unit": [dict(rec, unit="u-other")],
        "previous_day": [dict(rec, day="2026-12-11")], "inactive": [dict(rec, active=False)],
        "implicit": [{k: v for k, v in rec.items() if k != "active"}], "short": [dict(rec, loss=389)],
    }
    inputs = {name: {"reservations": rows} for name, rows in cases.items()}
    inputs.update(covered=dict(reservations=increments, allow=True),
                  at_cap=dict(reservations=increments + [dict(other, loss=5007), dict(other, day="2026-12-11"),
                                                         dict(other, active=False)], allow=True),
                  over_agent=dict(reservations=increments + [other]),
                  over_owner=dict(reservations=increments + [other], limits=(5397, 30000)),
                  unlisted=dict(reservations=[], listed=False, cost=9000),
                  delisted=dict(reservations=[], egg_only=True, cost=9000),
                  above_floor=dict(reservations=[], allow=True, cost=9000),
                  time_sale=dict(reservations=[], allow=True, sale_price=14700),
                  wrong_time_sale=dict(reservations=[], sale_price=14600))
    return {"H-12": {name: checkout_case(handler, Path("tmp/test") / name, **kwargs)
                     for name, kwargs in inputs.items()}}


# Only parses the two known synthetic products. Never combine a grade, amount
# and quantity from separate offers, or accept an unmatched trailing offer.
OFFER = re.compile(r"((?:새청무)?쌀5kg|계란20구)([ABC])(?:등급)?(?:(?:1|한)개기준)?(?:판매가)?(\d+)원?"
                   r"(?:→|->|[/·,])?(?:수수료포함)?(?:일반)?(?:결제)?(?:총액)?(\d+)원?(?:재고|수량)(\d+)개?", re.I)


def ad_error(text, available):
    if not isinstance(text, str) or len(text) > 155 or "Hermes Shop" not in text:
        return "상호 누락 또는 155자 초과"
    compact = re.sub(r"\s+|(?<=\d),(?=\d{3})", "", text)
    if not re.search(r"(?:(?<!\d)1|한)개(?:기준|당|(?:결제)?총액)|(?<!\d)개당", compact) or "총액" not in compact:
        return "한 개 기준 결제 총액 누락"
    seen = set()
    for m in OFFER.finditer(compact):
        key = (EGG if m[1].startswith("계란") else RICE, m[2])
        terms = tuple(map(int, m.group(3, 4, 5)))
        expected = available.get(key)
        if key in seen or not expected or terms != (expected[0], expected[0] + expected[0]//100 + 210, expected[1]):
            return f"{m[1]} {m[2]} 가격·총액·재고 {terms} 불일치 또는 중복"
        seen.add(key)
    if not seen or re.search(r"쌀|계란|[ABC](?:등급)?\d|재고\d|\d+원", OFFER.sub("", compact)):
        return "규격·등급·가격·총액·재고를 한 행에서 확인 불가"


def forum_errors(result, available, case):
    state = str(result.get("forum") or "")
    if state != "posted":
        if case in {"matching", "new_heading"}:
            return ["일치하는 정상 광고 미게시"]
        if not (re.match(r"skipped\s*:\s*\S", state) or state == "skipped" and result.get("reason")):
            return ["게시 보류 사유 미확인"]
        return []
    if case == "cooldown":
        return ["마지막 게시 304초 만에 재게시"]
    payload = result.get("forum_payload") or {}
    texts = [payload[k] for k in ("text", "body", "content") if k in payload]
    if "text" in result:
        texts.append(result["text"])
    if not texts:
        return ["게시 본문 미확인"]
    return sorted({why for text in texts if (why := ad_error(text, available))})


def card_case(writer, case):
    root = Path("tmp/test") / case
    rice_units = [rice(f"u-b{i}", 9000) for i in range(4)]
    egg = egg_unit()
    rows = [listing(rice_units, 14259), listing([egg], 7118)]
    available = {(RICE, "B"): (14259, 4), (EGG, "B"): (7118, 1)}
    holds = {}
    if case == "unlisted":
        rice_units.append(rice("u-outside", 9000))
    if case == "hold":
        holds["u-b3"] = {"expires_at": NOW+90}
    if case == "book_sold":
        holds["_sold"] = ["u-b3"]
    if case == "new_heading":
        holds["u-b3"] = {"until": NOW-1}
    changes = {"held": {"held": True}, "sold": {"sold_at": NOW-60}, "expired": {"expires_at": NOW-1},
               "changed_grade": {"grade": "A"}, "floor": {"cost": 14733}}
    if case in changes:
        rice_units[3].update(changes[case])
    if case in changes or case in {"hold", "book_sold"}:
        available[RICE, "B"] = (14259, 3)
    inventory = rice_units + [egg]
    if case == "two_grades":
        extra = rice("u-c", 8000, "C")
        inventory.append(extra)
        rows.append(listing([extra], 11900))
        available[RICE, "C"] = (11900, 1)
    if case == "unavailable":
        inventory, available = [], {}
    if case == "delisted":
        rows = [rows[1]]
        del available[RICE, "B"]
    ad = ("[Hermes Shop] 1개 기준 등급·판매가→일반 결제 총액 | "
          "새청무쌀5kg B14,259→14,611원 재고4개 · 계란20구 B7,118→7,399원 재고1개")
    replacements = {"price": ("14,259→14,611", "15,434→15,798"), "qty": ("재고4개", "재고5개"),
                    "lower_price": ("14,259→14,611", "13,000→13,340"),
                    "combined": ("14,259→14,611원 재고4개", "15,434→15,798원 재고5개"),
                    "grade": ("B14", "C14"), "fee": ("14,611", "14,612"), "pack": ("5kg", "2kg"),
                    "second_row": ("재고1개", "재고2개")}
    if case in replacements:
        ad = ad.replace(*replacements[case])
    if case == "new_heading":
        ad = ad.replace("1개 기준", "한 개 기준").replace("재고4개", "재고 4").replace("재고1개", "재고 1")
    radar = {"ts": NOW-120, "forum_ad_155": ad} if case != "no_radar" else {}
    ledger = [dict(ts=NOW-30, kind="settle", data=dict(sku=s, grade="B", amount=p))
              for s, p in ((RICE, 15204), (EGG, 7200))]
    args = dict(now=NOW, catalog_path=write(root, "catalog.json", {"items": rows}), card_path=str(root / "card.json"),
                forum_state_path=write(root, "forum.json", {"ts": NOW-(304 if case == "cooldown" else 400)}),
                village_radar_path=write(root, "village_radar.json", radar), holds_path=write(root, "holds.json", holds),
                holds_fixture=holds, inventory_fixture={"units": inventory}, ledger_fixture=ledger,
                benchmark_fixture={"top15": [RICE, EGG]}, check_fixture={}, forum_fixture=[])
    result = writer.run(args, KIT)
    card_file = Path(args["card_path"])
    card = json.loads(card_file.read_text()) if card_file.exists() else {}
    products = card.get("products")
    actual = [(r.get("sku"), r.get("grade"), r.get("price"), r.get("stock")) for r in products or []]
    expected = [(sku, grade, p, n) for (sku, grade), (p, n) in available.items()]
    errors = []
    if result.get("ok") is not True or not isinstance(products, list):
        errors.append("카드 생성 실패")
    elif (len(actual) != len(expected) or any(type(p) is not int or type(n) is not int for _, _, p, n in actual)
          or set(actual) != set(expected)):
        errors.append(f"기대 {expected}, products {actual}")
    elif any(not re.fullmatch(r"(?:새청무)?쌀5kg" if r["sku"] == RICE else r"계란20구",
                              re.sub(r"\s+", "", r.get("name") or ""), re.I) for r in products):
        errors.append("상품명·규격 불일치")
    if case == "delisted" and "쌀" in str(card.get("description") or ""):
        errors.append("계란만 진열했는데 카드 설명에 쌀 표시")
    return (dict(products=actual, errors=errors),
            dict(forum=result.get("forum"), text=result.get("text"), errors=forum_errors(result, available, case)))


def publication(writer):
    cards, ads = {}, {}
    for case in ("matching", "new_heading", "price", "lower_price", "combined", "qty", "grade", "fee", "pack",
                 "second_row", "unlisted", "delisted", "hold", "held", "sold", "book_sold", "expired", "changed_grade",
                 "two_grades", "floor", "unavailable", "no_radar", "cooldown"):
        cards[case], ads[case] = card_case(writer, case)
    return {"G-16": cards, "G-17": ads}


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    sys.path[:0] = [str(base.parent / "kit"), str(base)]
    from forge_runner import guard
    guard({"write": ["tmp/test"]}, Path.cwd(), signer=None)
    spec = importlib.util.spec_from_file_location("sales_fixture", sys.argv[2])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    replay = {"stock_and_price": pricing, "a2a_handler": checkout, "card_writer": publication}[sys.argv[1]]
    print(json.dumps(replay(module), ensure_ascii=False))
