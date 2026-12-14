def test(run, kit):
    holder={"sku":"G0026722f","unit":"u-holder","grade":"B"}
    tea={"sku":"G0746760c","unit":"u-tea","grade":"A","cert":{"cert":{"sku":"G0746760c"},"sig":"mock"}}
    stock={"units":[holder,tea]}
    assert run({"text":"뭐 파세요?","mock_inventory":{"units":[holder]}},kit)["state"]=="input_required"
    assert run({"text":"둥굴레차 하나 사고 싶어요","mock_inventory":stock},kit)["data"]["checkout_jwt"]
    assert run({"op":"revision","task_id":"t"},kit)["revision"]=="storefront-two-products-a2a-log"
    events=[]
    r=run({"text":"I would like to buy one paper towel holder.","task_id":"t","claimed_from":"buyer","mock_inventory":stock,"mock_events":events},kit)
    assert r["state"]=="completed" and [x["event"] for x in events]==["inquiry_received","purchase_requested","checkout_issued"]