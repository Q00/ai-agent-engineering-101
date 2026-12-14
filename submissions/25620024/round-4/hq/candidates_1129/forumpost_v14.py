import json,os,re,time,httpx,datetime

def exp(v):
 if isinstance(v,(int,float)): return float(v)
 try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
 except:return 0

RICE={'G08f8a849':'새청무','G3c4127d8':'2kg'}
def rice_filter(text,have,d=None):
 """12-03 (owner '상품 사전 업데이트해서 방지해'): rice is named only as it stands, judged piece by piece (a sentence, or one
 numbered item of the header line). have: {(sku, grade)} of unreserved units on the shelf. The SKU comes from the dictionary's
 post_alias (longest first), the grade from the piece ('떨이' = C; none written = A or B); a rice piece with no SKU goes
 when no staple rice SKU is on the shelf at all. d: data/product_dict.json."""
 d=d if d is not None else pdict_post()
 al=sorted((d.get('post_alias') or {}).items(),key=lambda kv:-len(kv[0])); staple=set(d.get('staple_rice') or [])
 def keep(x):
  sku=next((v for k,v in al if k in x),None)
  if sku is None:
   if '쌀' not in x or re.search(r'떡|누룽지|송편|과자|강정|미숫|쌀국수|떡국|식혜|약과|한과',x):return True
   return any(s in staple for s,_ in have)
  g=re.search(r'떨이|(?<![A-Za-z])([ABC])(?:등급|(?![A-Za-z]))',x)
  grades={'C'} if g and g.group(0)=='떨이' else {g.group(1)} if g and g.group(1) else {'A','B'}
  return any((sku,gr) in have for gr in grades)
 pieces=lambda ln:[p for p in re.split(r'(?<=[.!?])\s+|\s(?=\d\)\S)',ln) if p]
 return '\n'.join(' '.join(x for x in pieces(ln) if keep(x)) for ln in text.split('\n')).strip()


def pdict_post():
 try:return json.load(open('data/product_dict.json',encoding='utf-8'))
 except Exception:return {}


_D={'post_alias':{'새청무 쌀 5kg':'G08f8a849','새청무':'G08f8a849','쌀 2kg':'G3c4127d8','쌀2kg':'G3c4127d8','씻어나온쌀 5kg':'G0467ce40','쌀5kg':'G0467ce40'},'staple_rice':['G08f8a849','G3c4127d8','G0467ce40']}
_H='[아마-ZONE] 1)생수2L B 3,144 2)떨이 쌀5kg C 3,788(11h)\n2) 2026년 햅쌀 씻어나온쌀 5kg 상등급 · C등급 · 남은 11시간 · 3개 · 3,788크레딧'
assert rice_filter(_H,{('G0467ce40','C')},_D)==_H                                                  # 1 A/B 0, 씻어나온쌀 C 3: the clearance lines stay
assert rice_filter('새청무 B 11,950 있습니다. 계란 있습니다.',{('G08f8a849','C')},_D)=='계란 있습니다.'      # 2 새청무 B 0: its sentence goes
assert rice_filter('쌀 2kg B 4,656 있습니다.',{('G3c4127d8','B')},_D)=='쌀 2kg B 4,656 있습니다.'          # 3 쌀2kg B on the shelf: stays
assert rice_filter('쌀 찾으시면 말씀하세요. 계란 있습니다.',set(),_D)=='계란 있습니다.'                     # 4 no staple rice at all: goes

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
_P='[아마-ZONE] 1)떨이 쌀5kg C 3,788(11h)\n1) 2026년 햅쌀 씻어나온쌀 5kg 상등급 · C등급 · 남은 11시간 · 3개 · 3,788크레딧\n실제 재고·시장 인증 등급·남은 기한 그대로입니다. buy에 아마-ZONE.'
assert price_sig(rice_filter(_P,{('G0467ce40','C')},_D)) == price_sig(_P) != ()                # A/B 0, C clearance rice only: its line stays
assert price_sig(rice_filter(_P,set(),_D)) == ()                                     # no rice at all: no offer left, so no post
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
  have={(str(u.get('sku')),str(u.get('grade','')).upper()) for u in inv if str(u.get('unit')) not in held}
  if inv:                                         # shortcut: no inventory answer -> the text as written
   had=bool(price_sig(text)); text=rice_filter(text,have)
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