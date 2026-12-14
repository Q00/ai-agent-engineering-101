from logic import card_text, expanded, stocked_skus
import logic
from unittest.mock import patch

def standard_test(run,kit):
    clock=20*3600
    prov={'name':'ours','url':'old'}
    rows=[]
    def add(at,who):
        rows.append({'seq':len(rows)+1,'ts':at,'kind':'settle','round':4,
                     'data':{'shop':who,'sku':'Gab7c8b3d'}})
    for _ in range(359):add(clock-12*3600,'old')
    for _ in range(345):add(clock-12*3600,'other')
    for _ in range(15):add(clock-13*3600,'other')
    r=expanded(rows,'ours',[prov,{'name':'other','url':'other'}],clock)
    assert r['text']=='[최근 12시간 거래 1위]' and (r['value'],r['runner_up'])==(359,345)
    assert not expanded(rows,'new',[],clock)['text']
    stock=[{'sku':'x','unit':'a','grade':'A','kind':'goods'},
           {'sku':'x','unit':'b','grade':'B','kind':'goods'},
           {'sku':'y','unit':'c','grade':'C','kind':'food','expires_at':20},
           {'sku':'z','unit':'d','grade':'B','kind':'food','expires_at':4},
           {'sku':'w','unit':'e','grade':'A','kind':'goods','status':'sold'}]
    assert stocked_skus({'units':stock},10)==2
    prefix='[최근 12시간 거래 1위] 진열 2종. 여러 품목을 한 번에 말씀하시면 품목마다 결제서를 드립니다.'
    with patch.object(logic.Path,'is_file',return_value=False):
        text=card_text('[09~10시 거래 1위] 진열 6종. '+'계란 '*120,r['text'],2)
        assert text.startswith(prefix) and len(text)<=300 and text.count('진열')==1
        assert not card_text(text,None,2).startswith('[')
    listing='지금 살 수 있는 식품: 계란 · 총각김치 · 두부.'
    dirty=f'{logic.CTA} {logic.OLD_CTA} {logic.NEW_CTA} {logic.NEW_CTA} '+('가 '*135)+listing
    with patch.object(logic.Path,'is_file',return_value=True):
        changed=card_text(dirty,r['text'],2)
        assert changed.startswith('[최근 12시간 거래 1위] 진열 2종. '+logic.NEW_CTA)
        assert len(changed)<=300 and listing in changed and changed.count(logic.NEW_CTA)==1
        assert logic.CTA not in changed and logic.OLD_CTA not in changed
        assert card_text(changed,r['text'],2)==changed
    with patch.object(logic.Path,'is_file',return_value=False):
        reverted=card_text(changed,r['text'],2)
        assert reverted.startswith(prefix) and logic.NEW_CTA not in reverted

def test(run,kit):
    real_read=logic.read
    with patch.object(logic,'read',side_effect=lambda path, default=None: {} if path.name=='owner-card-lead-1206.json' else real_read(path,default)):
        standard_test(run,kit)
    with patch.object(logic,'read',return_value={'enabled':True,'copy':'exact copy'}):
        assert card_text('price note','unused',2)=='exact copy'
    return True
