def test(run, kit):
    out = run({'text': '계란 얼마예요?'}, kit)
    assert out.get('state') == 'input_required'
    out2 = run({'text': '산 물건이 고장 났어요'}, kit)
    assert out2.get('defer') is True
