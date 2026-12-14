from logic import active,priced,buyer_reply
import logic
from types import SimpleNamespace
from unittest.mock import patch

def test(run,kit):
    egg={'sku':'Gab7c8b3d','unit':'C1','name':'계란 20구','kind':'food','grade':'C','expires_at':8000,'list_price':12000}
    items=active({'units':[egg]},1000)
    owners=[{'sku':egg['sku'],'grade':'C','price':6500}]
    chain={'market_fee_bps':100,'network_fee_credits':420}
    assert priced(items,chain,owners,{},lambda *a:{'price':6500,'floor':6100},1000)[0]['owner_price']==6500
    assert not priced(items,chain,owners,{},lambda *a:{'price':6500,'floor':6600},1000)

    text='Gab7c8b3d 재고 있나요?'
    order={'id':9,'ts':990,'role':'buyer','text':text}
    matched={**egg,'grade':'B','price':7490}
    assert buyer_reply([order],[matched],'SUNGJINHO',1000,{},str,lambda *_:'paired')==('paired',9)
    assert buyer_reply([order],[egg],'SUNGJINHO',1000,{},str,lambda *_:'paired') is None

    class FlagRoot:
        def __init__(self, ledger_present):
            self.ledger_present = ledger_present

        def __truediv__(self, filename):
            assert filename == 'strategy-flags.json'
            return SimpleNamespace(is_file=lambda: self.ledger_present)

    isolated_root = FlagRoot(False)
    disabled=SimpleNamespace(is_file=lambda:False)
    with patch.object(logic,'ROOT',isolated_root), patch.object(logic,'CARD_COPY',disabled):
        assert logic.card_skills()==[
            {'id':key,'name':value,'description':value} for key,value in logic.PURPOSE.items()]

    known={'forum_post':'version: 30\n','shop_handler':'name: shop_handler\nversion: 38\n',
           'refund_watch':'version: invalid\n'}
    def permission(path,encoding):
        if path.parent.name not in known:
            raise FileNotFoundError
        return known[path.parent.name]

    enabled=SimpleNamespace(is_file=lambda:True)
    with (patch.object(logic,'ROOT',isolated_root), patch.object(logic,'CARD_COPY',enabled),
          patch.object(logic.Path,'read_text',permission)):
        rows=logic.card_skills()
        assert [row['id'] for row in rows]==['ask','checkout','price','restock','forum','refund']
        assert all(row['name']!=row['description'] and row['description'].startswith('[직접 만든 도구] ')
                   for row in rows)
        assert rows[0]['name']=='문의 이해 shop_handler v38'
        assert rows[1]['name']=='결제서 shop_checkout_intent_filter'
        assert rows[4]['name']=='알림 forum_post v30'
        assert rows[5]['name']=='환불 refund_watch'
        assert rows[1]['description']=='[직접 만든 도구] 가게 지갑으로 서명한 결제서를 드립니다. 등급·기한·값은 결제서에 그대로 적힙니다.'

    ledger_root = FlagRoot(True)
    with patch.object(logic,'ROOT',ledger_root), patch.object(logic,'CARD_COPY',enabled):
        with patch.object(logic,'strategy_on',return_value=False) as strategy:
            assert logic.card_skills()==[
                {'id':key,'name':value,'description':value} for key,value in logic.PURPOSE.items()]
            strategy.assert_called_once_with(ledger_root,'card_110','card-copy-110.json')
    with (patch.object(logic,'ROOT',ledger_root), patch.object(logic,'CARD_COPY',disabled),
          patch.object(logic,'strategy_on',return_value=True) as strategy,
          patch.object(logic.Path,'read_text',permission)):
        assert [row['id'] for row in logic.card_skills()]==['ask','checkout','price','restock','forum','refund']
        strategy.assert_called_once_with(ledger_root,'card_110','card-copy-110.json')
