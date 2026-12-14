def test(run, kit):
    sku = "G0026722f"
    unit = {"sku": sku, "unit": "u-fixture", "grade": "B"}
    row = {**unit, "cert": {"cert": dict(unit), "sig": "mock"}}
    request = {"data": {"acceptable": [sku]}, "task_id": "test-task"}
    result = run({**request, "mock_inventory": {"units": [row]}}, kit)
    assert result["state"] == "completed"
    assert result["reply"] == "inventory-units-fix: checkout issued for 3200 credits"
    assert result["data"]["checkout_jwt"]

    for rows, count in (
        ([], 0),
        ([{**row, "grade": "expired"}], 0),
        ([row, {**row, "unit": "u-other"}], 2),
    ):
        result = run({**request, "mock_inventory": {"units": rows}}, kit)
        assert result["state"] == "input_required"
        assert f"found {count} available units" in result["reply"]
    assert run({"op": "revision"}, kit)["revision"] == "inventory-units-fix"
