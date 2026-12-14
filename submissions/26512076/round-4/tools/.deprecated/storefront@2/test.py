def test(run, kit):
    result = run({"op": "revision"}, kit)
    assert result["revision"] == "storefront-product-inquiries-v2"
