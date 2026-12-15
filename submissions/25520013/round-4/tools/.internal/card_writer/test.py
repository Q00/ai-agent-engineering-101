def test(run, kit):
    rice = dict(unit="rice", sku="G08f8a849", name="쌀 5kg 상등급", grade="B", expires_at=102000)
    fixture = dict(now=100000, stock=[rice], prices={"rice": {"price": 12000}}, reserved={})
    claim = dict(sku=rice["sku"], grade="B", credits=12000)
    args = dict(dry=True, fixture=fixture, intro="어서 오세요. 동네 쌀과 반찬을 다룹니다.", products=[claim])
    result = run.native(args, kit)
    assert result["card"]["description"].startswith(args["intro"])
    assert "단골 할인 3% 기준" in result["card"]["description"]
    for rate, expect in [(0, ""), (.1, "10%"), (.055, "5.5%"), (.2, ""), (True, "")]:
        custom = dict(fixture, desk_policy=dict(regular_discount=rate))
        text = run.native(dict(args, fixture=custom), kit)["card"]["description"]
        assert (expect in text if expect else text == args["intro"])
    assert "error" in run.native(dict(args, intro="단골 할인 8%"), kit)
    assert len(run.native(dict(args, intro="가"*300),kit)["card"]["description"]) == 300
    assert result["card"]["products"][0]["name"] == "쌀 5kg"
    assert result["card"]["products"][0]["grade"] == "B"
    for unverified in (dict(claim, grade="A"), dict(claim, credits=11000), dict(claim, sku="absent")):
        assert "error" in run.native(dict(args, products=[unverified]), kit)
    assert "error" in run.native(dict(args, intro="쌀 5kg 재고 10개"), kit)
    fixture["reserved"] = {"rice": {"until": 110000}}
    assert "error" in run.native(args, kit)
