"""core_floor.py: rice first and a floor of four A/B units for four core SKUs (diagnosis 12-12 20:3x, under 100,000 of stock).

6-hour visits fell 189 -> 116 while 새청무 5kg stood at 0 on our shelf (16 sold, 12 bought; 2 planned a window, 0-1 came in).
Applied to the window's buy plan after buy_plan and before closeout: the rice line goes first with qty 3, and each core line
already in the plan asks for at least what brings its A/B shelf to 4. Caps, bands and max_window_credits are not touched:
supply still refuses a C or over-cap quote and still stops at the window's money. A core SKU with no line in the plan gets no
new line (a line needs its caps from buy_plan). Off from 12-14 18:00 KST, when hq/closeout.py takes over.
"""
RICE = "G08f8a849"
CORE4 = (RICE, "Gab7c8b3d", "G02f9f99c", "G159be1f8")    # 쌀 5kg, 계란 20구, 총각김치 2kg, 취나물
FLOOR = 4
RICE_QTY = 3
OFF_AT = 1797238800                                       # 2026-12-14 18:00 KST


def apply(plan, now):
    if now >= OFF_AT or not plan.get("items"): return plan
    items, judg, done = plan["items"], plan.get("judgment") or {}, []
    for it in items:
        if it.get("sku") not in CORE4 or it.get("stock20"): continue
        ab = int((judg.get(it["sku"]) or {}).get("ab_on_shelf", 0) or 0)
        need = max(0, FLOOR - ab)
        q = max(int(it.get("qty", 1)), RICE_QTY if it["sku"] == RICE else min(need, 2) if need else 0)
        if q != it.get("qty") or need > int(it.get("want", 0) or 0):
            it["qty"], it["want"] = q, max(int(it.get("want", 0) or 0), need, q); done.append(it["sku"])
    r = [i for i in items if i.get("sku") == RICE]
    if r: plan["items"] = r[:1] + [i for i in items if i is not r[0]]
    plan["core_floor"] = {"skus": done, "rice_first": bool(r), "floor": FLOOR, "off_at": OFF_AT}
    return plan


_p = {"items": [{"sku": "x", "qty": 1}, {"sku": "Gab7c8b3d", "qty": 1, "want": 1}, {"sku": RICE, "qty": 2, "want": 8}],
      "judgment": {"Gab7c8b3d": {"ab_on_shelf": 1}, RICE: {"ab_on_shelf": 0}}}
_r = apply(_p, OFF_AT - 1)
assert [i["sku"] for i in _r["items"]] == [RICE, "x", "Gab7c8b3d"] and _r["items"][0]["qty"] == 3 and _r["items"][0]["want"] == 8
assert _r["items"][2]["qty"] == 2 and _r["items"][2]["want"] == 3 and _r["items"][1] == {"sku": "x", "qty": 1}
assert apply({"items": [{"sku": RICE, "qty": 2}]}, OFF_AT)["items"][0]["qty"] == 2           # off at the close
assert apply({"items": [{"sku": "G159be1f8", "qty": 1, "want": 1}], "judgment": {"G159be1f8": {"ab_on_shelf": 5}}}, 0)["items"][0]["qty"] == 1
