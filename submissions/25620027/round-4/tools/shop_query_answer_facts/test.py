def test(run, kit):
    result = run({}, kit)
    assert result.get('mode') == 'catalogue response facts and quote-free preview'

    from logic import NON_ORDER
    assert NON_ORDER.search('취나물 가격과 포장량 확인 뒤에 구매 여부 말씀드릴게요.')
    assert not NON_ORDER.search('취나물 한 팩을 사겠습니다. 결제서 부탁합니다.')

previous_test=test
def test(run,kit):
    previous_test(run,kit)

    import logic
    assert logic.NON_ORDER.search('지금 재고와 가격이 궁금합니다.')
    assert not logic.NON_ORDER.search('가격이 궁금한데 결제서 부탁합니다.')
