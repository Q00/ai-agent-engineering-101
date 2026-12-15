def test(run, kit):
    result = run({}, kit)
    assert result["ok"] is True
    assert result["card"]["name"] == "온종일마트"
    assert result["card"]["skills"][0]["id"] == "product_inquiry"
