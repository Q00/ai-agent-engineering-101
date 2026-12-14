from pathlib import Path
import json,uuid

def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True);now=1795877907
 (p/'catalog').write_text(json.dumps({'items':[{'sku':'egg','name':'계란 20구','grade':'B','price':900,'units':['u','gone']},{'sku':'coffee','name':'커피','grade':'A','price':1500,'units':['c']}]}),encoding='utf8')
 a={'now':now,'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'inventory_fixture':{'units':[{'unit':'u','sku':'egg','grade':'B','kind':'food','expires_at':now+10000},{'unit':'gone','sku':'egg','grade':'B','kind':'food','expires_at':now-1},{'unit':'c','sku':'coffee','grade':'A','kind':'food'}]},'ledger_fixture':[{'kind':'settle','ts':now-4,'data':{'sku':'egg','grade':'B','amount':1000}},{'kind':'settle','ts':now-3,'data':{'sku':'coffee','grade':'A','amount':1400}}],'forum_fixture':[]}
 r=run(a,kit);assert r['ok'] and r['forum']=='posted',r
 assert r['text'].startswith('오늘 기한 타임세일') and '다시 오시면 5% 할인' in r['text'] and '커피' not in r['text'] and '시장 중간가 1000' in r['text'],r
 card=json.loads((p/'card').read_text());assert '다시 오시면 5% 할인' in card['description'] and '서명 결제서' in card['description'] and card['products'][0]['stock']==1
 assert run(dict(a,now=now+599),kit)['forum']=='skipped: cooldown'
 assert run(dict(a,now=now+600),kit)['forum']=='posted'
 assert not run(dict(a,card_path='card.json'),kit)['ok']
