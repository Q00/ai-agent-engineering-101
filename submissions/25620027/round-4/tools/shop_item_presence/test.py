from logic import milk_product, requested_missing

def test(run,kit):
    choose=lambda *_:(set(),set(),{})
    assert requested_missing('맥주 있나요?',[],{}, {},choose)==['맥주']
    assert requested_missing('김 있나요?',[],{}, {},choose)==['김']
    bread={'name':'우유 식빵','category':'식품>빵'}
    assert requested_missing('우유 있나요?',[bread],{}, {},choose)==['우유']
    assert requested_missing('우유 식빵 있나요?',[bread],{}, {},choose)==[]
    assert not milk_product(bread)
    assert run({},kit)['mode']

    from logic import valid_label
    assert all(not valid_label(x) for x in ['이 결제서는 진행하지 않겠습니다.', '오늘 실제 판매 재고', '정확한 가격과 수량'])
    assert valid_label('배드민턴 셔틀콕')

previous_test=test
def test(run,kit):
    previous_test(run,kit)

    import logic
    catalog={'G6e208aec':{'name':'생 삼겹살 구이용 500g','category':'식품>육류>기타 육류'}}
    rows=[('G6e208aec','A')]
    assert logic.contradictory('신선육류',rows,catalog)
    assert logic.contradictory('생 삼겹살 A등급',rows,catalog)
    assert not logic.contradictory('생 삼겹살 B등급',rows,catalog)
