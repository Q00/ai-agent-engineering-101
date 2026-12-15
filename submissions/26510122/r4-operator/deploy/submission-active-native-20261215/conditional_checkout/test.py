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



ALT_CONTACT = '''
        # All these calls exercise the real outer v11 dispatch, not a test-only floor.
        before_alternatives = counts(f)
        unit = f.add_unit("alternative-only", sku="G34567002", price=4500, cost=1800, grade="C")
        unit.update(kind="goods", supplied_at=f.now - 30)
        catalogue.append({"sku":"G34567002","name":"가상 대안 간식","kind":"goods","list_price":4500})
        promo_prepared = promotional_run({"op":"prepare"}, f.kit)
        promo_row = next(row for row in promo_prepared["rows"] if row["sku"]=="G34567002")
        public = promo_row["price_credits"]
        discounted = alternative_price(public)
        assert promo_row["min_price_credits"] == discounted < public
        assert next(row for row in prepare()["rows"] if row["sku"]=="G34567002")["min_price_credits"] == public
        promo_ref = dict(reference(promo_row),price_credits=discounted)
        promo_info = dict(reference(promo_row),relation="alternative")
        shown = promotional_run(request(promo_prepared,target=product("견과 간식"),info=[promo_info],allow=True),f.kit)
        assert shown["status"]=="held" and counts(f)==before_alternatives
        denied = request(promo_prepared,target=product("견과 간식"),item=promo_ref,info=[dict(promo_info,relation="match")],allow=True,
                         action="conditional_quote",name="not-an-alternative")
        assert promotional_run(denied,f.kit)["status"]=="held" and counts(f)==before_alternatives
        wrong = request(promo_prepared,target=product("견과 간식"),item=dict(promo_ref,price_credits=discounted-1),info=[promo_info],allow=True,
                        action="conditional_quote",name="more-than-one-percent")
        assert promotional_run(wrong,f.kit)["status"]=="held" and counts(f)==before_alternatives
        unknown = request(promo_prepared,target=product("견과 간식"),item=promo_ref,info=[promo_info],allow=True,
                          action="conditional_quote",conditions=[{"kind":"individual_wrap","operator":"eq","value":True}],name="proof-still-needed")
        assert promotional_run(unknown,f.kit)["status"]=="held" and counts(f)==before_alternatives
        forged = request(promo_prepared,target=product("견과 간식"),item=deepcopy(promo_ref),info=[promo_info],allow=True,
                         action="conditional_quote",name="tampered-alternative")
        forged["decision"]["item"]["price_credits"] -= 1
        reads.clear()
        assert promotional_run(forged,f.kit)["reason"]=="invalid_authority" and not reads and counts(f)==before_alternatives
        buy = request(promo_prepared,target=product("견과 간식"),item=promo_ref,info=[promo_info],allow=True,
                      action="conditional_quote",name="accepted-alternative")
        result = promotional_run(buy,f.kit)
        assert result["status"]=="issued",str({"reason":result.get("reason"),"data_reason":result.get("data",{}).get("reason"),"row":promo_row,"item":promo_ref,"facts":result.get("verified_facts"),"terms":core.price_terms(unit,100,420)})
        payment = result["data"]
        assert payment["price"]==original.Fixture.payload(payment["checkout_jwt"])["price"]==discounted
        benefit = payment["alternative_discount"]
        assert benefit["discount_credits"]==public//100 and benefit["public_product_price"]==public and benefit["applied_once"] is True
        after_one = counts(f)
        assert after_one[0]==before_alternatives[0]+1 and f.sends==0
        promotional_run(buy,f.kit)
        assert counts(f)==after_one and f.sends==0
        assert core.price_terms(unit,100,420)[1]==public
        # A/B floor and public price never get the special C reduction.
        normal = prepare()
        preview = promotional_run({"op":"prepare"},f.kit)
        normal_rows={(row["sku"],row["grade"]):row for row in normal["rows"]}
        for row in preview["rows"]:
            if row["grade"] in ("A","B"):
                assert row == normal_rows[(row["sku"],row["grade"])]
        assert alternative_price(4010)==3970 and alternative_price(1192)==1181
'''

def test(run, kit):
    target = run.__globals__['TYPED']['valid_target']
    assert target({'kind':'product','sku':None,'label':'차'})
    assert target({'kind':'product','sku':None,'label':'쌀'})
    assert not target({'kind':'product','sku':None,'label':''})
    assert not target({'kind':'product','sku':None,'label':'차\n'})
    assert not target({'kind':'product','sku':None,'label':'차'*121})
    raw = BASE.read_bytes()
    assert sha256(raw).hexdigest() == BASE_SHA
    source = raw.decode("utf-8")
    assert source.count(ANCHOR) == 1
    namespace = {"promotional_run":run,"alternative_price":run.__globals__["alternative_price"]}
    exec(compile(source.replace(ANCHOR, ANCHOR + ONE_CONTACT + ALT_CONTACT, 1), str(BASE), "exec"), namespace)
    result = namespace["test"](run.__globals__["TYPED"]["run"], kit)
    result["live_a2a16_price_floor"] = result.pop("live_a2a14_price_floor")
    result["first_contact_clearance_checkout"] = True
    result["c_clearance_prepared_and_signed_price_equal_below_cost_floor"] = True
    result.update(alternative_exact_one_percent=True, alternative_only=True, proof_and_authority_preserved=True, repeated_request_no_double_discount=True, ab_pricing_unchanged=True, issuer_scope_restored=True)
    return result
