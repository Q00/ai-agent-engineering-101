import time
def test(run, kit):
    g = run.__globals__; now = int(time.time())
    lines = [{'id': 'i1', 'sku': 'oat', 'name': '특 귀리 2kg', 'grade': 'A', 'units': [{'unit': 'u1', 'price': 2000, 'floor': 1500, 'hours': 500, 'hold': False, 'ref': None, 'cert': 'c'}]}]
    assert g['desk_op']({'text': '귀리 있어요?'}, kit, lines, now) is None
    post = g['shelf_post'](lines, now, 0, '')
    assert post.startswith('아마-ZONE') and '귀리' in post[:240] and '2,000' in post[:240] and 'buy에 아마-ZONE' in post[:240]
    assert g['shelf_post'](lines, now, 3, '장날').startswith('[장날 특가 3%]')
    u = lines[0]['units']
    extra = [{'sku': str(i), 'name': n, 'grade': 'B', 'units': u} for i,n in enumerate(['계란','김치','시금치','나물','가자미','고등어','두부','쌈채소'])]
    post = g['shelf_post'](lines + extra + [extra[0]], now, 0, '')
    assert '귀리' not in post and len([x for x in post.splitlines() if x.startswith('- ')]) == 6
    assert sum('계란' in x for x in post.splitlines() if x.startswith('- ')) == 1
    c = [{'sku':'c','name':'생수','grade':'C','units':[{'price':1234,'hours':49}]*3},{'sku':'d','name':'쌀','grade':'C','units':[{'price':2345,'hours':72}]},{'sku':'e','name':'차','grade':'C','units':[]}]
    post = g['shelf_post'](lines+c, now, 0, '')
    assert '생수 · 등급은 C지만 남은 기한 2일 · 1,234크레딧 · 재고 3개' in post.splitlines()[0][:240]
    assert g['shelf_post'](lines+[{'sku':'z','name':'차','grade':'C','units':[{'price':1,'hours':47}]}],now,0,'') == g['shelf_post'](lines,now,0,'')
    rice = [{'sku': 'r', 'name': '햅쌀 5kg', 'grade': 'B', 'units': u}]
    post = g['shelf_post'](lines + extra + rice, now, 0, '')
    rows = [x for x in post.splitlines() if x.startswith('- ')]
    assert all(any(w in x for w in ('쌀', '계란', '김치', '나물')) for x in rows[:4]) and '집밥 기본' in post
    assert '집밥 기본' not in g['shelf_post'](lines, now, 0, '')
