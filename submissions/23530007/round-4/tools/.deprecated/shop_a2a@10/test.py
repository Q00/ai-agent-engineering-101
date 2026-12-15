def test(run, kit):
    assert run({'_selftest': '쌀 있나요? 서명된 결제 영수증도 부탁드려요'}, kit)['defer'] is False
    assert run({'_selftest': '산 쌀이 상했어요'}, kit)['defer'] is True
    assert run({'_selftest': '환불해 주세요'}, kit)['defer'] is True
    assert run({'_selftest': '돈을 보냈는데 안 와요'}, kit)['defer'] is True