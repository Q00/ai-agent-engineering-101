"""core_floor.py: rice first and a floor of four A/B units for four core SKUs (diagnosis 12-12 20:3x, under 100,000 of stock).

6-hour visits fell 189 -> 116 while 새청무 5kg stood at 0 on our shelf (16 sold, 12 bought; 2 planned a window, 0-1 came in).
Applied to the window's buy plan after buy_plan and before closeout: the rice lines go first (5kg qty 4 to a shelf of 8, 2kg qty 2 to 3;
5kg stock at cost under 120,000, owner 12-12), and each other core line asks for at least what brings its A/B shelf to 4. Caps, bands and max_window_credits are not touched:
supply still refuses a C or over-cap quote and still stops at the window's money. A core SKU with no line in the plan gets no
new line (a line needs its caps from buy_plan). Off from 12-14 18:00 KST, when hq/closeout.py takes over.
"""
RICE = "G08f8a849"
RICE2 = "G3c4127d8"
EGG = "Gab7c8b3d"
CORE4 = (RICE, "Gab7c8b3d", "G02f9f99c", "G159be1f8", RICE2)   # 쌀 5kg, 계란 20구, 총각김치 2kg, 취나물 (+ 쌀 2kg)
FLOOR = 4
# 12-12 20:5x owner '쌀은 좀 더 사' (via diagnosis): 5kg 4 a window to 8 on the shelf, 2kg 2 to 3; rice stock at cost <= 120,000.
# 12-12 23:2x: qty 4 quotes came back with a C unit every time (22:43-23:22: 0 of 6 5kg quotes clean, C 견적 2 -> 18 an hour),
# and one C refuses the whole quote. Two quotes of 2 (the second through supply retry2) still plan 4 a window.
QTY = {RICE: 2, RICE2: 2}
FLOORS = {RICE: 8, RICE2: 3}
RICE_STOCK_MAX = 120000
RICE_QTY = QTY[RICE]
WINDOW_EXTRA = 30000
RICE_IN_LINE = 30000                                      # 12-13: 5kg counted in the stock-target line up to two bags
INV_ALL_MAX = 200000                                      # 12-13: all stock at cost (rice included); over it the freeze. 12-14 11:3x (diagnosis): 340k -> 200k
SHORT = ("G02f9f99c", "G159be1f8")                        # 총각김치 2kg, 취나물: short dates, to the floor only
FISH, FISH_B_CAP = "G82c2dc86", 5700                     # 12-13: 자반고등어 B cap (diagnosis), 3 units at most
OFF_AT = 1797238800                                       # 2026-12-14 18:00 KST


def rice_cost(it, judg):
    """5kg A/B on the shelf at cost (the 120,000 is 8 x 14,600 of 5kg; 2kg at ~5,000 is left out)."""
    return int(it.get("expected_unit_cost") or it.get("max_unit_cost") or 14600) * int((judg.get(it["sku"]) or {}).get("ab_on_shelf", 0) or 0)


def inv_for_line(inv, rice_ab, unit=14600):
    """12-13 10:2x (owner '응 따로 세도록 지시해', via diagnosis): the stock-target line (push 220,000) counts 5kg rice at cost only up
    to 30,000 (two bags); 5kg over that up to 120,000 is counted apart. All stock at cost over 340,000 freezes as before.
    -> (stock counted against the line, over 340,000)"""
    if inv is None: return None, False
    return inv - max(0, min(rice_ab * unit, RICE_STOCK_MAX) - RICE_IN_LINE), inv > INV_ALL_MAX


assert inv_for_line(224339, 7) == (224339 - (7 * 14600 - 30000), True) and inv_for_line(190000, 7)[1] is False and inv_for_line(100000, 1) == (100000, False)
assert inv_for_line(350000, 12) == (350000 - 90000, True) and inv_for_line(210000, 2) == (210000, True) and inv_for_line(None, 3) == (None, False)


def apply(plan, now):
    if now >= OFF_AT or not plan.get("items"): return plan
    items, judg, done = plan["items"], plan.get("judgment") or {}, []
    for it in items:
        if it.get("sku") not in CORE4 or it.get("stock20"): continue
        ab = int((judg.get(it["sku"]) or {}).get("ab_on_shelf", 0) or 0)
        need = max(0, FLOORS.get(it["sku"], FLOOR) - ab)
        q = max(int(it.get("qty", 1)), QTY[it["sku"]] if it["sku"] in QTY and need else min(need, 2) if need else 0)
        if it["sku"] in QTY:                              # up to the shelf goal; 5kg on the shelf plus this window under 120,000 at cost
            cost = int(it.get("expected_unit_cost") or it.get("max_unit_cost") or 14600)
            room = max(1, (RICE_STOCK_MAX - rice_cost(it, judg)) // cost) if it["sku"] == RICE else q
            q = min(q, need, room) if need else int(it.get("qty", 1))
        if q != it.get("qty") or need > int(it.get("want", 0) or 0):
            it["qty"], it["want"] = q, max(int(it.get("want", 0) or 0), need, q); done.append(it["sku"])
    # 12-13 10:2x (owner '응 따로 세도록 지시해', via diagnosis): with rice counted apart, 취나물 and 총각김치 (short dates) fill
    # only to the core floor of 4 A/B; a line at or over it goes.
    for it in [i for i in items if i.get("sku") in SHORT]:
        ab = int((judg.get(it["sku"]) or {}).get("ab_on_shelf", 0) or 0)
        if ab >= FLOOR: items.remove(it)
        else: it["qty"], it["want"] = min(int(it.get("qty", 1)), FLOOR - ab), min(int(it.get("want", 0) or 0) or FLOOR - ab, FLOOR - ab)
    # 12-13 13:2x (diagnosis): 자반고등어 B quoted 5,649 over our B cap 5,173 while ddolcom/SUNGJINHO sell B at 5,716/6,185. B cap 5,700,
    # at most 3 units; A cap and the C refusal as they were.
    for it in items:
        if it.get("sku") == FISH:
            c = dict(it.get("caps") or {}); c["B"] = max(int(c.get("B") or 0), FISH_B_CAP); it["caps"] = c
            if it.get("bands"): it["bands"] = [[it["bands"][0][0], max(int(it["bands"][0][1]), FISH_B_CAP)]] + [list(b) for b in it["bands"][1:]]
            it["max_unit_cost"] = max(int(it.get("max_unit_cost") or 0), FISH_B_CAP)
            it["qty"], it["want"] = min(int(it.get("qty", 1)), 3), min(int(it.get("want", 1) or 1), 3)
    # 12-12 22:xx (owner via diagnosis): 5kg may spend up to 30,000 over the window's money while its A/B shelf is under 8,
    # cumulative cash is not below 0 (cash guard first), and 5kg stock stays under 120,000 at cost. supply reads window_extra.
    for it in items:
        if it.get("sku") == RICE:
            ab = int((judg.get(RICE) or {}).get("ab_on_shelf", 0) or 0)
            ok = ab < FLOORS[RICE] and float(plan.get("cash_round", 0) or 0) >= 0
            it["window_extra"] = int(min(WINDOW_EXTRA, max(0, RICE_STOCK_MAX - rice_cost(it, judg)))) if ok else 0
    # 12-12 22:3x (diagnosis: eggs 0, '창 실제 지출 한도' at 22:25 behind 5kg's 15,543 over a 15,000 window): eggs go first. 5kg
    # still gets its own window_extra over the window money, so eggs no longer wait behind the rice that takes the whole window.
    r = [i for s in (EGG, RICE, RICE2) for i in items if i.get("sku") == s][:3]
    if r: plan["items"] = r + [i for i in items if not any(i is x for x in r)]
    plan["core_floor"] = {"skus": done, "rice_first": bool(r), "floor": FLOOR, "off_at": OFF_AT}
    return plan


_p = {"items": [{"sku": "x", "qty": 1}, {"sku": "Gab7c8b3d", "qty": 1, "want": 1}, {"sku": RICE, "qty": 2, "want": 8}],
      "judgment": {"Gab7c8b3d": {"ab_on_shelf": 1}, RICE: {"ab_on_shelf": 0}}}
_r = apply(_p, OFF_AT - 1)
assert [i["sku"] for i in _r["items"]] == ["Gab7c8b3d", RICE, "x"] and _r["items"][1]["qty"] == 2 and _r["items"][1]["want"] == 8
assert _r["items"][0]["qty"] == 2 and _r["items"][0]["want"] == 3 and _r["items"][2] == {"sku": "x", "qty": 1}
assert apply({"items": [{"sku": RICE, "qty": 2}]}, OFF_AT)["items"][0]["qty"] == 2           # off at the close
assert apply({"items": [{"sku": "G159be1f8", "qty": 1, "want": 1}], "judgment": {"G159be1f8": {"ab_on_shelf": 5}}}, 0)["items"] == []   # 12-13: at the floor, no line
_s = apply({"items": [{"sku": "G02f9f99c", "qty": 2, "want": 6}], "judgment": {"G02f9f99c": {"ab_on_shelf": 3}}}, 0)["items"][0]
assert _s["qty"] == 1 and _s["want"] == 1
_q = apply({"items": [{"sku": "x", "qty": 1}, {"sku": RICE2, "qty": 1, "want": 2, "expected_unit_cost": 5000}, {"sku": RICE, "qty": 2, "expected_unit_cost": 14600}],
            "judgment": {RICE: {"ab_on_shelf": 6}, RICE2: {"ab_on_shelf": 0}}}, 0)
assert [i["sku"] for i in _q["items"]] == [RICE, RICE2, "x"] and _q["items"][0]["qty"] == 2 and _q["items"][1]["qty"] == 2   # 5kg 6 on the shelf: 2 to 8
_c = apply({"items": [{"sku": RICE, "qty": 2, "expected_unit_cost": 14600}], "judgment": {RICE: {"ab_on_shelf": 7}}}, 0)
assert _c["items"][0]["qty"] == 1                                                     # 7 x 14,600 = 102,200: one more fits under 120,000
_w = apply({"cash_round": 5, "items": [{"sku": RICE, "qty": 2, "expected_unit_cost": 14600}], "judgment": {RICE: {"ab_on_shelf": 3}}}, 0)
assert _w["items"][0]["window_extra"] == 30000
assert apply({"cash_round": -1, "items": [{"sku": RICE, "qty": 2}], "judgment": {RICE: {"ab_on_shelf": 3}}}, 0)["items"][0]["window_extra"] == 0
assert apply({"items": [{"sku": RICE, "qty": 2}], "judgment": {RICE: {"ab_on_shelf": 8}}}, 0)["items"][0]["window_extra"] == 0
assert apply({"items": [{"sku": RICE, "qty": 2, "expected_unit_cost": 14600}], "judgment": {RICE: {"ab_on_shelf": 7}}}, 0)["items"][0]["window_extra"] == 120000 - 7 * 14600
_f = apply({"items": [{"sku": FISH, "qty": 4, "want": 5, "caps": {"A": 5466, "B": 5173}, "bands": [[4405, 5290], [5291, 5668]], "max_unit_cost": 5466}]}, 0)["items"][0]
assert _f["caps"] == {"A": 5466, "B": 5700} and _f["bands"] == [[4405, 5700], [5291, 5668]] and _f["max_unit_cost"] == 5700 and _f["qty"] == 3 and _f["want"] == 3
