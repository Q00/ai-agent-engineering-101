from logic import guard_food
def test(run,kit):
    fixture_fridge_guard()
    case={'sku':'G634cbcf6','kind':'goods','name':'갤럭시 휴대폰 카드 지갑 다이어리 케이스'}
    food={'sku':'G010b96aa','kind':'food','name':'고구마스틱 500g 대용량과자'}
    soap={'sku':'G01020304','kind':'goods','name':'세탁세제', 'category':'세탁세제'}
    assert guard_food('고구마스틱 500g 과자, 가게 지갑과 일치하는 서명된 결제서요.',[food,case])==[food]
    assert guard_food('고구마스틱과 갤럭시 휴대폰 케이스 주세요.',[food,case])==[food,case]
    assert guard_food('휴대폰 케이스는 필요 없고 과자만 주세요.',[food,case])==[food]
    assert guard_food('G634cbcf6 직접 살게요.',[case])==[case]
    assert guard_food('가게 지갑 서명이 유효한지 알려 주세요.',[case])==[]
    assert guard_food('과자와 세탁세제도 있어요?', [food,soap])==[food,soap]

def fixture_fridge_guard():
    from logic import declined, guard_food
    f={'sku':'G4e4eabdb','kind':'goods','name':'삼성무료설치 모델','category':'냉장/냉동고'}
    query='삼성 냉장고 RT31CG5624S9이 있나요? 결제서 부탁합니다. 판매하지 않으시면 구매하지 않겠습니다.'
    assert guard_food(query,[f])==[f]
    assert guard_food('삼성 RT31CG5624S9 재고와 가격은?', [f])==[]
    assert not declined(query)
    assert declined('삼성 냉장고 RT31CG5624S9을 사지 않을게요.')
    assert guard_food('LG 냉장고 재고 있나요?',[f])==[]
