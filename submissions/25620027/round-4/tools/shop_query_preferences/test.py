from logic import prefer, due_sku

def test(run,kit):
    c={'avoid':['큰포장','임박'],'never_c':True,'conds':{'small':{}},'declines':['blocked'],'median_price':4000,'due':['G12345678']}
    p={'matching':{'ok','blocked'},'grade':None}
    x=prefer(p,c,{},'평소 상품',True)
    assert x['grade']=='AB' and x['life_hours']==12 and x['small_only'] and x['price_cap']==8000 and x['matching']=={'ok'}
    x=prefer({**p,'grade':'C','life_hours':7},c,{},'C등급 대용량, 남은 기한 7시간 이상')
    assert x['grade']=='C' and x['life_hours']==7 and not x.get('small_only')
    assert due_sku(c,{'due_sku':'G12345678'},'계란도 주세요',set())=='G12345678'
