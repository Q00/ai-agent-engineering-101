def test(run, kit):
    sku = "G0026722f"
    unit = {"unit": "u-test", "sku": sku, "grade": "B"}
    row = {**unit, "cert": {"cert": unit, "sig": "mock"}}
    query = run({"text": "어떤 상품을 파나요?"}, kit)
    assert query["state"] == "input_required" and sku in query["reply"]
    request = {"text": "키친타월 걸이 하나 사고 싶어요.", "task_id": "test-task"}
    assert run({**request, "mock_inventory": {"units": []}}, kit)["state"] == "input_required"
    issued = run({**request, "mock_inventory": {"units": [row]}}, kit)
    assert issued["state"] == "completed" and issued["data"]["checkout_jwt"]
