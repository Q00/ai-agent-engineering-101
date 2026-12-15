def test(run, kit):
    overview = run({}, kit)
    assert overview.startswith("OK\n") and "24h 매출" in overview and "재고" in overview
    text = run({"sku":"G08f8a849"}, kit)
    assert text.startswith("OK\n") and "G08f8a849" in text
    assert "24h 판매" in text and "6h SKU 문의" in text and "확인 시장 정산 점유" in text
    assert len(text) <= 800
    assert any(token in text for token in ("95%", "아직 모름")) and "n=" in text
    action = run({"action":"buy"}, kit)
    assert action.startswith("OK\n") and "매입 확정" in action and len(action) <= 600
    for action in ("market", "turnover", "windows", "share"):
        detail = run({"action": action}, kit)
        assert detail.startswith("OK\n") and len(detail) <= 800
    return {"characters":len(text), "action_characters":len(action), "sku":"G08f8a849"}


_before_prices_without_extra_call = test
def test(run, kit):
    from unittest.mock import patch
    result = _before_prices_without_extra_call(run, kit)
    choice = '쌀 B 미가격 1개 · 하한 11,580 → price {"sku":"G08f8a849","grade":"B","credits":14700}'
    with patch.dict(run.__globals__, {"price_options":lambda *args:[choice]}):
        assert choice in run({},kit)
        direct = run({"action":"price","sku":"G08f8a849"},kit)
        assert choice in direct and len(direct)<=600
    return result
