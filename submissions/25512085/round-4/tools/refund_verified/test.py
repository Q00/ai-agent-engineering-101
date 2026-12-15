def test(run, kit):
    out = run({'ledger_seq':'1','reason':'테스트'}, kit)
    assert out.get('ok') is True
    assert out.get('tested') is True
    return True