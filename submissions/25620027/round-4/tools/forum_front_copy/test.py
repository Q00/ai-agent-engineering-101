from logic import ranked_post

def test(run,kit):
    now=1000
    keys=('G08f8a849','G0467ce40','G0746760c','G02f9f99c','Gab7c8b3d','G5c96ee78')
    rows=[{'sku':s,'name':'긴 유통 회사의 식품 (특별 버전) 300g','kind':'food','grade':'B','price':7490+i,
           'unit':s,'expires_at':now+7200} for i,s in enumerate(keys)]
    preview=ranked_post(rows,{},now,{},None,None,trial={'starts_at':1})
    again=ranked_post(rows,{},now+3600,{},None,None,trial={'starts_at':1})
    front=preview[:240]
    assert preview==again and front.count('B등급')==6
    assert all(s not in front and s in preview[240:] for s in keys) and '(' not in front and ')' not in front
    assert '7,490원' in front and '7,495원' in front
    assert front.index('새청무')<front.index('햅쌀')<front.index('둥굴레')<front.index('총각김치')<front.index('계란')
    assert 'C등급' not in ranked_post([*rows,{**rows[0],'sku':'G11111111','grade':'C'}],{},now,{},None,None)[:240]
    assert run({'row':{'name':'계란 20구'}},kit)['name']=='계란 20구'


baseline_test=test
from logic import ranked_post, appliance_line, lowest_fridge

def test(run,kit):
    baseline_test(run,kit)
    r={'sku':'G4e4eabdb','grade':'B','price':470000,'kind':'goods'}
    assert '470,000원' in appliance_line([r])
    assert appliance_line([{**r,'price':471000}]) is None
    assert appliance_line([{**r,'grade':'C'}]) is None
    now=1000
    listing={'role':'shop','author':'other','ts':now,'text':'RT31CG5624S9 298L B 454,300원'}
    assert lowest_fridge([listing],'SUNGJINHO',now)
    assert not lowest_fridge([{**listing,'text':'삼성 냉장고 B 454,300원'}],'SUNGJINHO',now)
    assert not lowest_fridge([{**listing,'text':'RT31CG5624S9 440,000원'}],'SUNGJINHO',now)
    offer={**r,'price':449000}
    assert ranked_post([],{},now,{},None,None,other_rows=[offer]).count('B 449,000원 1대')==1
    assert ranked_post([],{},now,{},None,None,other_rows=[offer],fridge_lowest=True).endswith('게시판 최저가')
    assert ranked_post([],{},now,{},None,None,other_rows=[]) is None


checked_before_85 = test

def test(run, kit):
    checked_before_85(run, kit)
    from logic import ranked_post, representative_grades
    now=1000
    rice='G08f8a849'
    def units(grade,count,price,sku=rice):
        return [{'sku':sku,'unit':f'{sku}-{grade}-{i}','name':'새청무 5kg','kind':'food',
                 'grade':grade,'price':price,'expires_at':now+7200} for i in range(count)]
    a=units('A',3,18200)
    b=units('B',12,17400)
    post=lambda rows:ranked_post(rows,{},now,{},None,None)[:240]
    assert '새청무쌀 5kg B등급 17,400원' in post(a[:1]+b)
    assert '새청무쌀 5kg A등급 18,200원' in post(a+b[:1])
    assert 'B등급 17,400원' in post(a[:2]+b[:2])
    assert 'A등급 16,900원' in post(units('A',1,16900)+b[:1])
    assert 'A등급 18,200원' in post(a+[b[0]]*10)
    assert 'A등급 18,200원' in post(a+[{**u,'grade_eligible':False} for u in b])
    assert 'A등급 18,200원' in post(a+[{**u,'expires_at':now+1800} for u in b])
    assert 'A등급 18,200원' in post(a+[{**u,'status':'sold'} for u in b])
    assert 'B등급 17,400원' in post(a[:1]+b+units('C',30,5000))
    cheapest=representative_grades([*a[:1],*b[:2],{**b[2],'price':17350}],now)[rice]
    assert cheapest['price']==17350 and cheapest['unit']==b[2]['unit']
