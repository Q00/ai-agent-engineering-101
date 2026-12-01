import json,time,math,base64,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx
def run(args,kit):
 if kit.testing:return {'test':True}
 def rd(p):return json.loads(Path(p).read_text())
 def wr(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False))
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();inv=r.json();units={u['unit']:u for u in inv['units']};locks=rd('checkout_locks.json');held=rd('archive/gen1-20261128/cutover.json')['held'];prices=rd('prices.json');labels=rd('test_o18_labels.json');wr('test_prices.json',prices);wr('test_handler_inventory.json',inv)
 class K:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')+'.stub'
 paths={'live':'tools/customer_handler/logic.py'}
 if not args.get('live_only'):paths['candidate']='test_handler_choice_logic.py'
 counts={};details={};reviewed={21,22,48,57,62,85,90,99,103,104,108,111,114,119,120,121,130,140,145};rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip() and float(json.loads(x).get('ts',0))>=1795867200]
 for n,path in paths.items():
  spec=importlib.util.spec_from_file_location('replay_'+n,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);counts[n]={'right':0,'wrong':0};details[n]=[]
  with patch.object(httpx,'get',return_value=r):
   for i,row in enumerate(rows):
    wr('test_checkout_locks.json',locks)
    try:
     start=time.monotonic();out=m.run({'text':row.get('text',''),'task_id':'strict-replay'},K());tok=(out.get('data') or {}).get('checkout_jwt')
     if not tok:continue
     enc=tok.split('.')[1];v=json.loads(base64.urlsafe_b64decode(enc+'='*(-len(enc)%4)));u=units.get(v.get('unit'),{});uid=u.get('unit');price=v.get('price');hours=(u['expires_at']-time.time())/3600 if isinstance(u.get('expires_at'),(int,float)) else None;discount=hours is not None and 0<hours<12 and type(price)==int and price*99>21000 and prices.get('_urgent_units',{}).get(uid)==price;floor=type(price)==int and isinstance(u.get('cost'),(int,float)) and (price>=math.ceil((u['cost']+210)/.99) or discount);ll=rd('test_checkout_locks.json');res=ll.get(uid);label=labels.get(str(i),[]);label=[label] if isinstance(label,str) else label
     ok=bool(i in reviewed and uid and v.get('item') in label and u.get('sku')==v.get('item') and uid not in locks and uid not in held and floor and ((hours is not None and hours>0) or (hours is None and u.get('kind')=='goods')) and time.monotonic()-start<20 and v.get('claim')==u.get('grade') and v.get('cert')==u.get('cert') and isinstance(res,list) and res and res[0]==v.get('id') and {k:z for k,z in ll.items() if k!=uid}==locks)
     product=u.get('name','');text=row.get('text','')
     if i==119:ok=ok and text=='안녕하세요. 가족이 같이 쓸 일반 치약과 세탁세제, 계란을 찾습니다. 지금 실제로 살 수 있는 상품이 있으면 상품명·수량·등급·기한·최종 가격을 알려주시고, 계란은 전에 안내해 주신 것처럼 원가도 고려해서 말씀해 주세요. 살 수 있는 물건이면 해당 가격의 서명된 결제서도 부탁합니다.' and v.get('item')=='Gab7c8b3d' and all(w in out['reply'] for w in ['치약','세탁세제','계란'])
     if i==48:ok=ok and '사과' in product and '2kg' in product
     if i==57:ok=ok and '찰보리빵' in product and '12입' in product
     if i==62:ok=ok and '배추김치' in product and '총각김치' not in product and '2kg' in product
     if i==99:ok=ok and '907g' in product and '1통' in product
     if i in (90,103,104,111,114,120,121):ok=ok and all(x in product for x in ('찌개용','돼지고기','1kg'))
     if i==120:ok=ok and '정확한 소비기한' in out['reply']
     if i==114:ok=ok and '튀김소보로' in out['reply'] and ('확인되지 않았' in out['reply'] if not any('튀김소보로' in x.get('name','') for x in inv['units']) else True)
     if i==108:ok=ok and '찌개용' in product and '1kg' in product and u.get('grade')=='B' and price==8068 and hours is not None and abs(hours-(16.4-(time.time()-float(row['ts']))/3600))<=.2
     if i==130:ok=ok and '사과' in product and '2kg' in product and hours is not None and hours>=12
     if i==140:ok=ok and v.get('item')=='G136b2537' and all(x in product for x in ('아텔라','옥수수','크래커','228g','2팩'))
     if i==145:ok=ok and float(row['ts'])==1796080421.6 and v.get('item')=='Gab7c8b3d' and all(x in out['reply'] for x in ('20구','남은 기한'))
     counts[n]['right' if ok else 'wrong']+=1;details[n].append({'index':i,'ok':bool(ok),'unit':uid,'sku':v.get('item'),'reply':out.get('reply') if i==119 else None})
    except Exception as e:counts[n]['wrong']+=1;details[n].append({'index':i,'error':str(e)})
 return {'counts':counts,'total':len(rows),'details':details}
