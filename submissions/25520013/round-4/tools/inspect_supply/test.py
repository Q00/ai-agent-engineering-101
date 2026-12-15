def test(run,kit):
    f=run.__globals__["summary"]
    row=dict(sku="G08f8a849",grade="B",held=0,estimated_net_margin=3361,expected_units_before_supply=.74,cash_recovery_hours=.5,recoverable_before_end=True)
    d=dict(ts=100,window_open=True,effective_end=200,stockout_buy=[row]*50)
    out=f(d,{},101)
    assert out.count(' → buy ')==1
    assert len(out)<800 and "0.74" in out and '"mode":"preview"' in out
    assert "look {}" in f(d,{},301)
    assert "buy " not in f(dict(d,ts=1797174000),{},1797174000)
    assert "0건" in f(d,{"sku":"X"},102)
    return "supply filtering and cutoff"


_pre_calendar_test=test
def test(run,kit):
    result=_pre_calendar_test(run,kit)
    import runpy,time
    from pathlib import Path
    from unittest.mock import patch
    fake=dict(purchase_until=lambda t:200, REOPEN_START=100, REOPEN_SKUS={"tea":"차"},
              supply_footer=lambda t:"공급",reopening_text=lambda:"세 품목 한정",
              reopen_panel=lambda now,units:["상한 1개"],latest_inventory_units=lambda:[])
    with patch.object(Path,"is_file",return_value=True),patch.object(runpy,"run_path",return_value=fake):
        with patch.object(time,"time",return_value=199):
            assert "상한 1개" in run({"sku":"tea"},kit)
            assert "요청 품목은 매입 중단" in run({"sku":"other"},kit)
        with patch.object(time,"time",return_value=200):
            assert "예약·시험 포함 매입 중단" in run({},kit)
    return result
