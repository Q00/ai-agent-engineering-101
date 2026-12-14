import json,os,re,time,httpx,datetime

def exp(v):
 if isinstance(v,(int,float)): return float(v)
 try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
 except:return 0

RICE={'G08f8a849':'새청무','G3c4127d8':'2kg'}
def rice_filter(text,avail):
 """12-02 (owner '추천대로 처리', #1796148441-0): rice is named only as it stands. A sentence naming 새청무 or rice 2kg goes when
 that SKU has no unreserved A/B unit; any other rice sentence goes when neither has one."""
 def keep(x):
  if '새청무' in x:return 'G08f8a849' in avail
  if '쌀' in x and re.search(r'2\s*kg',x,re.I):return 'G3c4127d8' in avail
  if '쌀' in x:return bool(avail)
  return True
 return '\n'.join(' '.join(x for x in re.split(r'(?<=[.!?])\s+',ln) if keep(x)) for ln in text.split('\n')).strip()
_T='새청무 쌀 5kg B 11,950 있습니다. 쌀 2kg B 4,656 있습니다. 계란도 있습니다.'
assert rice_filter(_T,{'G08f8a849','G3c4127d8'})==_T
assert rice_filter(_T,{'G3c4127d8'})=='쌀 2kg B 4,656 있습니다. 계란도 있습니다.'
assert rice_filter(_T+' 쌀 찾으시면 말씀하세요.',set())=='계란도 있습니다.'
def price_sig(text):
 """12-03: what a post offers: its lines with a price (names and greetings left out)."""
 return tuple(sorted(l.strip() for l in str(text).split('\n') if '크레딧' in l))


def posted_same(text, now, within=1200, path='data/book.jsonl'):
 """12-03 (diagnosis): 05:15-05:46 the same offer went up every 5 minutes; customers see only the newest 10 posts. The
 same offer again within 20 minutes does not go."""
 sig = price_sig(text)
 try:
  for l in reversed(open(path, encoding='utf-8').readlines()[-3000:]):
   if '"forum_post"' not in l: continue
   z = json.loads(l)
   if z.get('type') != 'forum_post' or now - float(z.get('ts') or 0) > within: continue
   if price_sig(z.get('text')) == sig: return True
 except Exception: pass
 return False


assert price_sig('[아마-ZONE] 1)생수\n김동균님 1번\n1) 생수 · B등급 · 3,144크레딧\n실제 재고') == ('1) 생수 · B등급 · 3,144크레딧',)
assert price_sig('실제 재고·시장 인증 등급·남은 기한 그대로입니다. buy에 아마-ZONE.') == ()


def run(args,kit):
 text=str(args.get('text','')).strip(); key=str(args.get('key','regular'))
 if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
 # 12-01: the exit filter (as words.scrub): a sentence with an internal word does not go on the forum
 bad=re.compile(r"원가|매입가|도매가|마진|상한선|상한가|단가\s*상한|매입\s*상한|bnet|policy|handbook|hq/|tools/|점장|Codex|Claude|골든",re.I)
 text='\n'.join(' '.join(s for s in re.split(r'(?<=[.!?])\s+',ln) if not bad.search(s)) for ln in text.split('\n')).strip()
 if not text:return {'ok':False,'error':'only_internal_words'}
 # Only accept a lead when the lead explicitly names the same discounted food,
 # C grade, and an expiry window; never infer acceptance from a generic request.
 if not args.get('thread'):
  now=time.time(); candidates=args.get('lead_candidates',[])
  try:
   inv=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json().get('units',[])
  except: inv=[]
  try:
   held={json.loads(l).get('unit') for l in open('data/book.jsonl',encoding='utf-8').readlines()[-3000:] if '"reservation"' in l and json.loads(l).get('reserved_until',0)>now}
  except Exception:held=set()
  avail={str(u.get('sku')) for u in inv if str(u.get('grade','')).upper() in ('A','B') and str(u.get('unit')) not in held}
  if inv:                                         # shortcut: no inventory answer -> the text as written
   had=bool(price_sig(text)); text=rice_filter(text,avail)
   if not text:return {'ok':False,'error':'rice_not_on_shelf'}   # a post that was only rice we do not have does not go
   # 12-03 05:52: the rice lines went and only 'buy에 아마-ZONE.' was left, and it went up: a post with no offer left does not go
   if had and not price_sig(text):return {'ok':False,'error':'nothing_left_to_offer'}
  if price_sig(text) and posted_same(text,now):return {'ok':False,'error':'same_offer_within_20_min'}
  sale=[]
  for u in inv:
   if str(u.get('grade','')).upper()!='C': continue
   e=exp(u.get('expires_at'))
   if e<=now or e-now>86400: continue
   n=str(u.get('name',''))
   if any(w in n for w in ('나물','반찬','김치','곡물','식품','계란','쌀')): sale.append((n,e))
  chosen=None
  for c in candidates:
   if not isinstance(c,dict) or not c.get('accepted'): continue
   cn=str(c.get('customer','')).strip(); item=str(c.get('item','')).strip()
   if not cn or not item or str(c.get('grade','')).upper()!='C': continue
   for n,e in sale:
    if item in n and (c.get('hours') is None or abs(float(c.get('hours'))-(e-now)/3600)<=1):
     chosen=cn;break
   if chosen:break
  if chosen:text=chosen+'님, '+text
 if kit.testing:return {'ok':True,'dry':True,'text':text,'key':key}
 body={'text':text}
 if args.get('thread'):body['thread']=args['thread']
 r=httpx.post(kit.market.rstrip('/')+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 try:j=r.json()
 except:j={'raw':r.text[:200]}
 if r.status_code==429:return {'ok':False,'status':429,'body':j,'wait':j.get('wait',5)}
 if r.status_code!=200:return {'ok':False,'status':r.status_code,'body':j}
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'type':'forum_post','key':key,'text':text,'ts':int(time.time()),'post':j},ensure_ascii=False)+'\n')
 return {'ok':True,'post':j,'text':text}