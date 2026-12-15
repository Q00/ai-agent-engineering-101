def test(run, kit):
    cases = [
        {},
        {"text": "상품 문의"},
        {"text": "구매 확정", "data": {"sku": "x", "price": 1}, "history": []},
        {"claimed_from": "untrusted", "task_id": "t1", "context_id": "c1"},
    ]
    for args in cases:
        result = run(args, kit)
        assert result == {"defer": True}
