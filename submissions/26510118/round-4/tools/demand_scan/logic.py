import os,json,time,re
import httpx
from collections import Counter
PATH='data/tables/demand.json'
BASE=['세탁기','매트리스','밥솥','전기밥솥','냉장고','청소기','전자레인지','텔레비전','TV','건조기','식탁','소파','수납장','이불','침대','책상','테이블','컴퓨터','노트북','에어컨','정수기','가습기','공기청정기','식기세척기','토퍼','서랍장']
ALIASES={'전기밥솥':'밥솥','텔레비전':'TV'}
def readlines(path):
 out=[]; bad=0
 try:
  with open(path,encoding='utf-8') as f:
   for line in f:
    try:
     x=json.loads(line)
     if isinstance(x,dict):out.append(x)
     else:bad+=1
    except (ValueError,TypeError):bad+=1
 except FileNotFoundError:pass
 return out,bad
def words_for(text,vocab):
 text=str(text or '').casefold(); found=[]; spans=[]
 for w in sorted(vocab,key=lambda x:(-len(x),x)):
  for m in re.finditer(re.escape(w.casefold()),text):
   if any(m.start()<b and m.end()>a for a,b in spans):continue
   spans.append((m.start(),m.end())); v=ALIASES.get(w,w)
   if v not in found:found.append(v)
 return found
def classify(reply):
 s=str(reply or '')
 if '카탈로그' in s and '없' in s:return 'not_in_market'
 if '판매 가능 재고는 없습니다' in s:return 'no_stock'
 if '결제서' in s:return 'in_stock'
 return 'other'
def build(talk,orders,has_orders,stock,catalog,now,hours):
 vocab=set(BASE)
 for x in stock.get('items',[]):
  if isinstance(x,dict):
   for w in re.findall(r'[가-힣A-Za-z]{2,}',str(x.get('name',''))):vocab.add(w)
 for x in catalog:
  leaf=str(x.get('category','')).split('>')[-1].strip()
  if 2<=len(leaf)<=20:vocab.add(leaf)
 buckets=Counter(); items={}; count=0
 source=orders if has_orders else talk
 for row in source:
  t=row.get('at' if has_orders else 'ts')
  if type(t) not in (int,float) or not now-hours*3600<=t<=now:continue
  count+=1
  if has_orders:
   result=row.get('result'); bucket={'checkout':'in_stock','offered':'in_stock','no_stock':'no_stock','not_in_market':'not_in_market'}.get(result,'other')
   words=[]
   for it in row.get('items',[]) if isinstance(row.get('items',[]),list) else []:
    if isinstance(it,dict):
     w=str(it.get('word') or '').strip()
     if w:
      matches=words_for(w,vocab)
      for z in matches or [w[:80]]:
       if z not in words:words.append(z)
  else:bucket=classify(row.get('reply'));words=words_for(row.get('text',''),vocab)
  buckets[bucket]+=1
  for w in words:
   if w not in items:items[w]={'word':w,'asks':0,'in_stock':0,'no_stock':0,'not_in_market':0,'catalog':[],'our_sku':[]}
   d=items[w];d['asks']+=1
   if bucket!='other':d[bucket]+=1
 rows=[]
 for w,d in items.items():
  match=[x for x in catalog if w.casefold() in (str(x.get('name',''))+' '+str(x.get('category',''))).casefold()]
  match.sort(key=lambda x:(x.get('list_price',0),x.get('sku','')))
  d['catalog']=[{k:x.get(k) for k in ('sku','name','list_price','category')} for x in match[:3]]
  # This is a list of matching target-table SKUs, not evidence of current physical stock.
  targets={x.get('sku') for x in stock.get('items',[]) if isinstance(x,dict)}
  d['our_sku']=[x['sku'] for x in match if x.get('sku') in targets][:3]
  rows.append(d)
 rows.sort(key=lambda x:(-x['asks'],x['word']))
 return {'schema':1,'at':int(now),'hours':hours,'messages':count,'buckets':{k:buckets[k] for k in ('in_stock','no_stock','not_in_market','other')},'items':rows,'not_in_market_top':[{'word':x['word'],'asks':x['not_in_market']} for x in sorted(rows,key=lambda x:(-x['not_in_market'],x['word'])) if x['not_in_market']>0], 'source':'orders' if has_orders else 'talk','note':'문의 메시지 기준이며 고유 고객 수가 아님. our_sku는 재고 목표표 일치 SKU로 실재고 증거가 아님.'}
def run(args,kit):
 hours=args.get('hours',24);top=args.get('top',15)
 if type(hours) not in (int,float) or not 0<hours<=720 or type(top) is not int or not 1<=top<=30:return {'ok':False,'error':'invalid_arguments'}
 try:
  with open('data/tables/stock.json',encoding='utf-8') as f:stock=json.load(f)
  if not isinstance(stock,dict) or not isinstance(stock.get('items'),list):raise ValueError('stock format')
  talk,bad=readlines('logs/talk.jsonl');has_orders=os.path.isfile('data/orders.jsonl');orders,bad2=readlines('data/orders.jsonl') if has_orders else ([],0)
 except (OSError,ValueError) as e:return {'ok':False,'error':'input_error','detail':str(e)}
 catalog=[];issue=None
 try:
  with httpx.Client(timeout=12,trust_env=False,follow_redirects=False) as c:
   r=c.get('https://market.ourolabs.ai/api/catalog');r.raise_for_status();doc=r.json()
  catalog=doc.get('items') if isinstance(doc,dict) else doc
  if not isinstance(catalog,list) or not catalog or any(not isinstance(x,dict) or not isinstance(x.get('sku'),str) or type(x.get('list_price')) is not int for x in catalog):raise ValueError('invalid catalog')
 except (httpx.HTTPError,ValueError,TypeError):catalog=[];issue='카탈로그 조회 실패: 카탈로그 없이 답변 결과만 집계'
 result=build(talk,orders,has_orders,stock,catalog,time.time(),hours)
 if issue:result['note']+=' '+issue
 if bad or bad2:result['note']+=' JSON 불량 줄 %d개 제외.'%(bad+bad2)
 dry=bool(args.get('dry_run')) or kit.testing
 if not dry:
  try:
   os.makedirs('data/tables',exist_ok=True)
   with open(PATH,'w',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
  except OSError as e:return {'ok':False,'error':'write_error','detail':str(e)}
 ranked=sorted((x for x in result['items'] if x['no_stock']),key=lambda x:(-x['no_stock'],x['word']))
 return {'ok':True,'dry_run':dry,'at':result['at'],'hours':hours,'messages':result['messages'],'buckets':result['buckets'],'items':result['items'][:top],'no_stock_top':ranked[:3],'not_in_market_top':result['not_in_market_top'][:top],'source':result['source'],'note':result['note']}
