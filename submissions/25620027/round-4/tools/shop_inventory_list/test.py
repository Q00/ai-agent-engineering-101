from types import SimpleNamespace
from unittest.mock import patch
import httpx

def test(run, kit):
    assert run.__globals__['matches']('지금 살 수 있는 전체 재고 목록을 알려 주세요.')
    def unit(i,sku='S00006',grade='B',**kw):
        key=f'u{i:04d}'
        return dict(dict(unit=key,cert={'cert':{'unit':key},'sig':'fixture'},sku=sku,kind='food',cost=1000,list_price=4200,grade=grade,expires_at=1900000000,name='시험 상품'*15),**kw)
    b=unit(1); units=[b,b,unit(2),unit(3,expires_at=1600000000),unit(4,cert=None),unit(5,grade='C'),unit(6,grade='C',cost=4300,list_price=5000),unit(7,list_price=900),unit(8,expires_at=None),unit(9,kind='industrial',expires_at=1600000000)]
    units += [unit(100+i,sku=f'S{i+100:05d}') for i in range(24)]
    url='http://market.ourolabs.ai:12345/api/inventory'; calls=[]
    def get(address,**kw):
        assert address==url and kw['headers']=={'Authorization':'Bearer test-only'} and kw['follow_redirects'] is False
        calls.append(address)
        return httpx.Response(200,json={'units':units},request=httpx.Request('GET',url))
    def price(u,book,p,previous,agent_trade=False):
        assert u['unit']==u['cert']['cert']['unit'] and p['sku']==u['sku'] and p['category']==u['kind'] and p['grade']==u['grade'] and p['qty']==1 and previous is None and not agent_trade
        assert book['sku']['S00006:B']['median']==4000 and book['category']['food:B']['median']==4100
        return {'price':4800,'floor':max(u['cost'],1200)}
    fake=SimpleNamespace(market=url.rsplit('/api/',1)[0],token=lambda role: {'shop':'test-only'}[role]); g=run.__globals__
    raw='{"values":{"S00006":{"B":{"median_credits":4000}}},"by_category":{"food":{"B":{"median_credits":4100}}}}'
    with patch.object(g['httpx'],'get',side_effect=get), patch.object(g['runpy'],'run_path',return_value={'price':price,'stamp':lambda x:x}) as loader, patch.object(g['time'],'time',return_value=1700000000), patch.object(g['Path'],'read_text',return_value=raw):
        for text in ('S00006 재고 있나요?', '한 개 살게요', '전체 목록 할인'):
            assert run({'text':text},fake)=={'defer':True}
        assert not calls
        a=run({'text':'어떤 SKU들이 있는지 목록 부탁합니다'},fake); b=run({'text':'모든 상품', 'page':2},fake)
        loader.assert_called_with(str(g['Path']('tools/shop_quote/logic.py')))
    inv=a['data']['inventory']; assert len(inv)==26 and inv==b['data']['inventory']
    assert [(r['grade'],r['qty'],r['price'],r['remaining_seconds']) for r in inv if r['sku']=='S00006']==[('B',2,4200,200000000),('C',1,4200,200000000)]
    assert a['data']['next_page']==2 and b['data']['page']==2 and a['reply']!=b['reply'] and max(len(a['reply']),len(b['reply']))<=1700
    with patch.object(g['runpy'],'run_path',return_value={}), patch.object(g['httpx'],'get',return_value=httpx.Response(503,request=httpx.Request('GET',url))):
        assert run({'text':'판매 가능 재고 목록'},fake)=={'reply':'재고를 확인하지 못했습니다','state':'completed'}
