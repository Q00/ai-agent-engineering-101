import pathlib

def test(run, kit):
    pathlib.Path("state/restock_test.json").unlink(missing_ok=True)
    pay = {"to": "0x" + "11" * 20, "wei": "1000", "data": "ab"}
    cands = [{"sku": "A", "name": "계란", "list_price": 10000, "shelf_hours": 96},
             {"sku": "B", "name": "부추", "list_price": 9000, "shelf_hours": 48},
             {"sku": "C", "name": "김치", "list_price": 10000, "shelf_hours": 168},
             {"sku": "D", "name": "쌀 5kg", "list_price": 30000, "shelf_hours": 720}]
    inv = {"balance": 4000000, "units": [{"sku": "A", "unit": "u1"}]}
    q = [(402, {"quote": "q1", "total": 4000, "units": ["x"], "pay": pay}),          # B: 4,000 <= 0.65*9,000
         (402, {"quote": "q2", "total": 16000, "units": ["y", "z"], "pay": pay})]    # C: 8,000 a unit > 6,500
    r = run({"candidates": cands, "_sim": {"inventory": inv, "quotes": q}}, kit)
    got = {b["sku"]: b["status"] for b in r["bought"]}
    assert got == {"B": "bought", "C": "too_dear"}, r        # A skipped (in stock); D (rice) not reached: no quotes left
    full = {"balance": 4000000, "units": [{"sku": "Z", "unit": f"u{i}"} for i in range(150)]}
    assert run({"candidates": cands, "_sim": {"inventory": full, "quotes": []}}, kit)["bought"] == []
    over = {"balance": 4000000, "units": [{"sku": "Z", "unit": f"u{i}"} for i in range(105)]}
    ro = run({"candidates": cands, "_sim": {"inventory": over, "quotes": [(402, {"quote": "qo", "total": 3000, "units": ["o"], "pay": pay})], "sold12": {"C": 4}}}, kit)
    assert [b["sku"] for b in ro["bought"] if b["status"] == "bought"] == [], ro   # 11-30 user: hard cap 90, nothing over it
    rb = run({"candidates": cands, "_sim": {"inventory": over, "quotes": [(402, {"quote": "qb", "total": 3000, "units": ["b"], "pay": pay})], "sold12": {"C": 4}, "boost": {"force": True, "max_units": 120, "bonus": 1}}}, kit)
    assert rb["bought"] and rb["bought"][0]["sku"] == "A", rb   # boost: 100 units < 120, normal mode (A first), not only sold-out sellers
    qa = [(402, {"quote": "qa", "total": 119000, "units": [{"unit": "h1", "grade": "B", "expires_at": None}], "pay": pay})]
    ra = run({"candidates": [{"sku": "H", "name": "청소기", "list_price": 195010, "shelf_hours": None}], "keep": {"H": 1}, "a_only": ["H"], "_sim": {"inventory": inv, "quotes": qa}}, kit)
    assert ra["bought"] and ra["bought"][0]["status"] == "not_a", ra   # A grade only (11-28 14:20)
    qm = [(402, {"quote": "qm2", "total": 134677, "units": [{"unit": "h2", "grade": "A", "expires_at": None}], "pay": pay})]
    rm2 = run({"candidates": [{"sku": "H", "name": "청소기", "list_price": 195010, "shelf_hours": None}], "keep": {"H": 1}, "max_cost_ratio": {"H": 0.75}, "_sim": {"inventory": inv, "quotes": qm}}, kit)
    assert rm2["bought"][0]["status"] == "bought", rm2                              # 0.69 of list allowed for this kind
    closed = run({"candidates": cands[1:2], "_sim": {"inventory": inv, "quotes": [(429, {"wait": 300})]}}, kit)
    assert closed["window_closed"] and closed["wait"] == 300
    many = {"balance": 4000000, "units": [{"sku": "Z", "unit": f"u{i}"} for i in range(75)]}
    extra = cands + [{"sku": "E%d" % i, "name": "x", "list_price": 9000} for i in range(25)]
    q2 = [(402, {"quote": "q7", "total": 4000, "units": ["x"], "pay": pay}), (402, {"quote": "q6", "total": 9000, "units": ["y"], "pay": pay})]
    soft = run({"candidates": extra, "_sim": {"inventory": many, "quotes": q2}}, kit)
    assert [b["sku"] for b in soft["bought"] if b["status"] == "bought"] == ["A"], soft      # 75 units (soft cap 70, hard 90): core sellers only, 1 each
    kq = [(402, {"quote": "q5", "total": 9000, "units": ["k1", "k2", "k3"], "pay": pay})]
    k0 = run({"candidates": cands[:1], "keep": {"A": 4}, "_sim": {"inventory": many, "quotes": list(kq)}}, kit)
    assert not [b for b in k0["bought"] if b.get("sku") == "A"], k0             # perishable with no sale in 12 h: not refilled (11-27 08:10)
    kp = run({"candidates": cands, "keep": {"A": 4}, "_sim": {"inventory": many, "quotes": kq, "sold12": {"A": 3}}}, kit)
    assert kp["bought"][0]["sku"] == "A" and kp["bought"][0]["qty"] == 3, kp      # keep 4: inventory has A? no -> buys up to target in one quote
    import time as _t
    old = [(402, {"quote": "q4", "total": 2000, "units": [{"unit": "o1", "expires_at": _t.time() + 5 * 3600}], "pay": pay})]
    ro = run({"candidates": [{"sku": "F", "name": "두부", "list_price": 5000, "shelf_hours": 24}], "_sim": {"inventory": inv, "quotes": old}}, kit)
    assert ro["bought"][0]["status"] == "too_old", ro                            # 5 h left of a 24 h shelf: not paid
    qc = [(402, {"quote": "qc", "total": 2000, "units": [{"unit": "c1", "grade": "C", "expires_at": _t.time() + 700 * 3600}], "pay": pay})]
    rcg = run({"candidates": [{"sku": "H", "name": "생수", "list_price": 5400, "shelf_hours": 720}], "_sim": {"inventory": inv, "quotes": qc}}, kit)
    assert rcg["bought"][0]["status"] == "grade_c", rcg                          # a C grade lot is not bought
    vk = run({"candidates": [{"sku": "G", "name": "계란", "list_price": 12900, "shelf_hours": 96}], "keep": {"G": 5},
              "_sim": {"inventory": inv, "quotes": [(402, {"quote": "q3", "total": 6000, "units": [{"unit": "g1", "expires_at": _t.time() + 80 * 3600}], "pay": pay})], "sold12": {"G": 1}}}, kit)
    assert vk["bought"][0]["qty"] == 1, vk                                        # sold 1 in 12 h: keep at most 1, not 5
    mq = [(402, {"quote": "qm", "total": 3000, "units": [{"unit": "m1", "grade": "A", "expires_at": _t.time() + 700 * 3600}], "pay": pay})]
    rm = run({"candidates": cands, "_sim": {"inventory": inv, "quotes": mq, "mkt3": {"HOT": 40},
              "catalog": {"HOT": {"name": "둥굴레차", "list_price": 4580, "shelf_hours": 720, "kind": "food"}}}}, kit)
    assert rm["bought"][0]["sku"] == "HOT", rm                                   # the market's best seller goes first
    order = run({"candidates": [{"sku": "Q", "name": "찰보리빵 18개입", "list_price": 13500, "shelf_hours": 48},
                                {"sku": "P", "name": "단팥빵 1개", "list_price": 3000, "shelf_hours": 48}],
                 "_sim": {"inventory": inv, "quotes": [(402, {"quote": "q9", "total": 1500, "units": ["p"], "pay": pay}),
                                                       (402, {"quote": "q8", "total": 6000, "units": ["q"], "pay": pay})]}}, kit)
    assert [b["sku"] for b in order["bought"]][:1] == ["P"], order                  # the single bun before the 18-pack
    lotc = [(402, {"quote": "qL", "total": 10000, "units": [{"unit": "l1", "grade": "B", "expires_at": _t.time() + 150 * 3600}, {"unit": "l2", "grade": "C", "expires_at": _t.time() + 150 * 3600}], "pay": pay}),
            (402, {"quote": "qL1", "total": 2500, "units": [{"unit": "l3", "grade": "B", "expires_at": _t.time() + 150 * 3600}], "pay": pay})]
    rl = run({"candidates": [{"sku": "L", "name": "취나물", "list_price": 3950, "shelf_hours": 168}], "keep": {"L": 3},
              "_sim": {"inventory": inv, "quotes": lotc, "sold12": {"L": 9}}}, kit)
    assert rl["bought"][0]["status"] == "bought" and rl["bought"][0]["qty"] == 1, rl   # 11-29: a C unit in the lot: one unit asked instead
    ww = run({"candidates": cands[1:2], "_sim": {"inventory": inv, "quotes": [(429, {"wait": 20}), (402, {"quote": "qW", "total": 4000, "units": ["w"], "pay": pay})]}}, kit)
    assert ww["bought"] and ww["bought"][0]["status"] == "bought", ww                 # 11-29: a 20 s wait is waited, not slept through
    sp = [(402, {"quote": "qS", "total": 6000, "units": [{"unit": "s1", "grade": "B", "expires_at": _t.time() + 22 * 3600}], "pay": pay})]
    rs = run({"candidates": [{"sku": "S", "name": "시금치", "list_price": 10900, "shelf_hours": 48}], "keep": {"S": 2}, "_sim": {"inventory": inv, "quotes": list(sp), "sold12": {"S": 5}}}, kit)
    assert rs["bought"][0]["status"] == "bought", rs                                 # 11-29: a fast seller at 22 h of 48 h is bought
    rs2 = run({"candidates": [{"sku": "S", "name": "시금치", "list_price": 10900, "shelf_hours": 48}], "keep": {"S": 2}, "_sim": {"inventory": inv, "quotes": [(402, dict(sp[0][1], quote="qS2"))], "sold12": {"S": 2}}}, kit)
    assert rs2["bought"][0]["status"] == "too_old", rs2                              # a slow one is not
    at = {"balance": 4000000, "units": [{"sku": "Z", "unit": f"u{i}"} for i in range(91)] + [{"sku": "A", "unit": "a1"}]}
    rk = run({"candidates": cands[:1], "keep": {"A": 3}, "_sim": {"inventory": at, "quotes": [(402, {"quote": "qK", "total": 6000, "units": ["k1", "k2"], "pay": pay})], "sold12": {"A": 3}}}, kit)
    assert rk["bought"] and rk["bought"][0]["sku"] == "A", rk                       # 11-30 user: a kept kind is topped up even at the cap
    pathlib.Path("state/restock_test.json").unlink(missing_ok=True)
    return r
