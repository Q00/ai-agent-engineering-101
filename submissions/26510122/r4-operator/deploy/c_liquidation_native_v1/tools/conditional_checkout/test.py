"""Run typed checkout regressions and a first-contact C-grade checkout."""
from hashlib import sha256
from pathlib import Path


BASE = Path("codex-r4/conditional-checkout-8-test-frozen.py")
BASE_SHA = "faf4543ada77464a20873b3138bc4e779c5f46a55767496ccc97132ebf6e3ab2"
ANCHOR = "        assert counts(f) == once and once[1] == 1 and f.sends == 0"
ONE_CONTACT = '''

        sku = "G34567001"
        unit = f.add_unit("clearance-only", sku=sku, price=4500, cost=1800, grade="C")
        unit.update(kind="goods", supplied_at=f.now - 30)
        catalogue.append({"sku": sku, "name": "가상 정리 상품", "kind": "goods", "list_price": 4500})
        prepared = prepare()
        row = next(row for row in prepared["rows"] if row["sku"] == sku)
        original_terms = core.run.__globals__["_r4_clearance_original_pricing"][0]
        reference_base, floor = original_terms(unit, 100, 420, 900)
        assert floor < unit["cost"]
        assert floor - floor // 100 - 210 >= 900 + reference_base // 100 + 210
        assert row["min_price_credits"] == row["price_credits"] == floor
        checkout = request(prepared, target=exact(sku), item=reference(row), action="conditional_quote",
                name="first-contact-clearance", conditions=[
                    {"kind": "price_credits", "operator": "lte", "value": floor},
                    {"kind": "grade", "operator": "eq", "value": "C"}])
        issued = run(checkout, f.kit)
        assert issued["status"] == "issued", issued.get("reason")
        data = issued["data"]
        assert data["price"] == original.Fixture.payload(data["checkout_jwt"])["price"] == floor
        assert counts(f) == (once[0] + 1, once[1], once[2] + 1) and f.sends == 0
'''


def test(run, kit):
    raw = BASE.read_bytes()
    assert sha256(raw).hexdigest() == BASE_SHA
    source = raw.decode("utf-8")
    assert source.count(ANCHOR) == 1
    namespace = {}
    exec(compile(source.replace(ANCHOR, ANCHOR + ONE_CONTACT, 1), str(BASE), "exec"), namespace)
    result = namespace["test"](run.__globals__["TYPED"]["run"], kit)
    result["live_a2a16_price_floor"] = result.pop("live_a2a14_price_floor")
    result["first_contact_clearance_checkout"] = True
    result["c_clearance_prepared_and_signed_price_equal_below_cost_floor"] = True
    return result
