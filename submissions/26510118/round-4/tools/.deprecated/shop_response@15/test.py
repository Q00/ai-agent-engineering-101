from pathlib import Path
from hashlib import sha256

def test(run,kit):
 src=Path('data/response_v13_test.py').read_bytes();assert sha256(src).hexdigest()=='eeabf5f16a2d9b9f91b9628388c12d693c80c89277ba43ad6e6f066e890cfd13'
 a=" g['add']=saved_add\n";s=src.decode();assert s.count(a)==1
 b=r'''
 lk={};m={};q=('problem',None,None,False);key='signature-retry'
 first=D(None,k,r,p,m,lk,t,X,set(),'손님',key,text);assert 'data' in first
 previous=dict(lk['zinus']);before=len(audit)
 def retry(msg,owner=key,at=t):return D(None,k,r,p,m,lk,at,q,set(),'손님',owner,msg)
 for msg in ['서명이 확인 안 됩니다.','매트리스 서명 검증 실패','invalid signature']:
  assert retry(msg)['data']==first['data'] and lk['zinus']==previous and len(audit)==before
 assert 'data' not in retry('서명이 확인 안 됩니다.','other')
 assert retry('입금했는데 서명이 확인 안 됩니다.').get('defer')
 assert retry('서명 검증 실패, 환불 부탁합니다.').get('defer')
 assert 'data' not in retry('서명이 확인 안 됩니다.',at=previous['expires_at'])
 units.remove(z);assert 'data' not in retry('서명이 확인 안 됩니다.');units.append(z)
 keep=units[:];orig_read=g['read'];cat='가구/침구>가구>'
 def good(sku,name,category,retail=296000):
  return dict(z,sku=sku,unit='fixture-'+sku,name=name,category=cat+category,list_price=retail,cost=retail//2)
 chair=good('G2cb8041b','클라우드백 책상 의자 T800MQ','소파/의자/스툴');desk=good('G0a6afe01','파로마 솔트 전동책상 1400','테이블/책상/식탁');desk2=good('G1f5b4f3b','철제 원목 컴퓨터 책상','수납/장식 가구',57900);table=good('G00000001','원목 식탁','테이블/책상/식탁');cab=good('G00000002','책상 옆 수납장','수납/장식 가구')
 g['read']=lambda c,path,**kw:{'units':units,'restock':{'open':True}} if path=='inventory' else {'items':[chair,desk,desk2,table,cab]}
 def deskcall(msg,mem=None,codes=(),locks=None):
  w=next((w for w in r['words'] if w in msg),'');parsed=('ask',w,None,not w)
  return D(None,k,r,p,{} if mem is None else mem,{} if locks is None else locks,t,parsed,set(codes),'손님','desk-test',msg)
 units[:]=[chair,table,cab]
 for msg in ['책상 있나요?', '안녕하세요. 집에서 쓰던 책상이 고장 나서 교체하려고요. 책상 판매 재고가 있으면 제품명·크기·등급·상태와 보증 조건, 최종가를 알려주세요. 책상만 찾고 있고, 확인한 뒤 결정할게요.', '그건 책상 의자라서 제가 찾는 물건이 아닙니다. 고장 난 책상 자체의 재고가 있는지, 책상 제품명·크기·등급·상태·보증 조건과 최종가를 확인해 주세요. 책상 재고가 없으면 없다고 말씀해 주세요.']:
  y=deskcall(msg,{'item':'책상','offer':chair['sku'].lower(),'quote':[chair['unit'],296000]});assert 'data' not in y and r['msg']['window_open'] in y.get('reply','') and all(v['name'] not in y['reply'] for v in units),y
 for msg,codes in [('책상 의자 있나요?',()),('이 상품 있나요?',(chair['sku'].lower(),))]:
  y=deskcall(msg,codes=codes);assert chair['name'] in y['reply'] and 'data' not in y,y
 for v in (desk,desk2):
  units[:]=[chair,table,cab,v];y=deskcall('책상 있나요?');assert v['name'] in y['reply'] and chair['name'] not in y['reply'] and 'data' not in y,y
  locks={};y=deskcall('책상 의자는 필요 없고 책상만 살게요.',{'item':'책상','offer':chair['sku'].lower(),'quote':[chair['unit'],296000]},locks=locks);assert chair['unit'] not in locks and chair['name'] not in y.get('reply',''),y
 units[:]=keep;g['read']=orig_read
'''
 ns={};exec(compile(s.replace(a,b+a,1),'<desk-and-signature-regression>','exec'),ns);return ns['test'](run,kit)