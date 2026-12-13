# shop_orders (v19.13, 2026-12-14, Claude): writes the order sheet of each customer message to data/orders.jsonl.
# It wraps understand and _core of the response chain and never changes a reply or a decision.
_os_u=globals().get('understand');_os_c=globals().get('_core');_OS={}
QN={'한':1,'하나':1,'두':2,'둘':2,'세':3,'셋':3,'네':4,'넷':4,'다섯':5}
def _os_qty(s):
 m=re.search(r'(\d{1,2})\s*(?:대|개|세트|채|장)',s)
 if m:return int(m.group(1))
 m=re.search(r'(한|하나|두|둘|세|셋|네|넷|다섯)\s*(?:대|개|세트|채|장)',s)
 return QN[m.group(1)] if m else None
def _os_skus(s):
 sk=set(x.upper()[0]+x[1:].lower() for x in re.findall(r'[Gg][0-9a-fA-F]{8}',s))
 try:
  for i in json.loads((D/'tables'/'stock.json').read_text(encoding='utf-8')).get('items',[]):
   n=str(i.get('catalog_name') or i.get('name') or '')
   if len(n)>5 and n[:24] in s:sk.add(str(i.get('sku')))
 except Exception:pass
 return sorted(sk)
NIM=r'(?m)^([^\n:]{1,20}): (?:그 품목은 )?시장 카탈로그'
def _os_result(y):
 if not isinstance(y,dict):return 'other',[],None
 if y.get('defer'):return 'deferred',[],None
 s=str(y.get('reply') or '');sk=_os_skus(s)
 j=(y.get('data') or {}).get('checkout_jwt') if isinstance(y.get('data'),dict) else None
 if j:
  co=None
  try:
   import base64;b=str(j).split('.')[1];p=json.loads(base64.urlsafe_b64decode(b+'='*(-len(b)%4)));co=[p.get('item'),p.get('price')]
  except Exception:pass
  return 'checkout',sk,co
 if re.search(r'등급 / [0-9,]+원',s):return 'offered',sk,None
 if '판매 가능 재고는 없습니다' in s:return 'no_stock',sk,None
 if re.search(NIM,s) or ('카탈로그' in s and '어느 가게도' in s):return 'not_in_market',sk,None
 if '취급하지 않습니다' in s:return 'out_of_scope',sk,None
 return 'other',sk,None
if _os_u and _os_c:
 def understand(k,raw,hist,r,p,t):
  U=_os_u(k,raw,hist,r,p,t);_OS['u']=U;return U
 def _core(a,k):
  _OS.clear();y=_os_c(a,k)
  try:
   if isinstance(a,dict) and a.get('text') and not getattr(k,'testing',False):
    raw=str(a.get('text'))[:1500];U=_OS.get('u') or {};res,sk,co=_os_result(y)
    try:ws=[w for w in wanted_words(rules181(load('talk_rules')),raw.casefold())][:5]
    except Exception:ws=[]
    q=_os_qty(raw);it=[]
    if U.get('item') or U.get('sku'):it.append({'word':U.get('item'),'sku':U.get('sku'),'qty':q})
    it+=[{'word':w,'sku':None,'qty':q if not it else None} for w in ws if w!=U.get('item')]
    try:rw=re.findall(NIM,str(y.get('reply') or ''))
    except Exception:rw=[]
    it+=[{'word':w.strip(),'sku':None,'qty':None} for w in rw if w.strip() not in [x.get('word') for x in it]]
    notes=[str(x) for x in (U.get('specs') or [])+(U.get('topics') or [])][:6]+['제외: '+str(x) for x in (U.get('exclude') or [])][:3]
    row=dict(at=int(time.time()),**{'from':str(a.get('claimed_from') or '')[:100]},intent=U.get('intent'),items=it[:6],budget=U.get('budget'),notes=notes,result=res,skus=sk[:6],checkout=co,parsed=bool(U))
    with (D/'orders.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
  except Exception:pass
  return y
def run(args,kit):return {'ok':False,'error':'library: shop_orders is loaded by shop_response'}
