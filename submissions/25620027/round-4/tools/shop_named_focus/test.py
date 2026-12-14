from logic import current_focus, focus_text
def test(run,kit):
    query='가자미는 결제 가능한 단위가 없다니 빼겠습니다. 자반고등어 B등급 6,732원으로 결제서 보내주세요.'
    target=current_focus(query,[])
    assert target['sku']=='G82c2dc86' and target['price']==6732 and target['grade']=='B'
    assert '가자미' not in focus_text(target)
    coffee='UCC 하와이 코나 커피 12개입이 있나요? C등급, 4,072원 맞나요? 캔맥주도 있나요?'
    target=current_focus(coffee,[])
    assert target['sku']=='G00c60e91' and '캔맥주' not in focus_text(target)
    assert current_focus('실큰두부 B등급 3,000원. 총각김치 A등급 9,000원.',[]) is None
    target=current_focus('UCC 코나 커피 12개입 B등급 6,083원, 2개 부탁합니다.',[])
    assert '12개입' not in focus_text(target) and '2개 부탁' in focus_text(target)
