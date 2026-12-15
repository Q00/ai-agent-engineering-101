from pathlib import Path
import base64,hashlib,zlib
ROOT=Path('tools/shop_response'); DATA=Path('data')
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):
 f=ROOT/(p+'.py')
 if not f.is_file() or f.resolve()!=Path.cwd()/f or f.stat().st_size>32000:raise ValueError('source unavailable')
 return f.read_bytes()
def replace(s,a,b):
 if s.count(a)!=1:raise ValueError('patch anchor mismatch')
 return s.replace(a,b,1)
SELECT='''
def refs(s):
 sizes={(n,{'리터':'l','인치':'inch','킬로그램':'kg'}.get(u,u)) for n,u in re.findall(r'(?<![a-z0-9.])(\\d+(?:\\.\\d+)?)\\s*(리터|인치|킬로그램|inch|kg|l)(?![a-z0-9])',s)}
 models={v for v in re.findall(r'(?<![a-z0-9])[a-z0-9][a-z0-9-]{4,31}(?![a-z0-9])',s) if re.search('[a-z]',v) and re.search(r'\\d',v) and not re.fullmatch(r'\\d+(?:l|kg|inch)|'+S,v)}
 brands={v for v in ('삼성','캐리어','위니아','다이슨','쿠쿠','쿠첸','코웨이','필립스','샤오미') if v in s}
 if '엘지' in s or re.search(r'(?<![a-z0-9])lg(?![a-z0-9])',s):brands.add('lg')
 return models,sizes,brands
'''
NARROW='''
 if selecting:
  found=refs(s);full=set();picked=set();kind=next((w for w in r['words'] if w in s),'')
  for u in U.values():
   if not scope(u) or u['list_price']<p['adjustable']['inquiry_min_retail']:continue
   title=u['name'].casefold();sku=u['sku'].casefold()
   if len(norm(title))>=5 and norm(title) in norm(s):full.add(sku)
   if any(found) and all(a<=b for a,b in zip(found,refs(title))) and (not kind or kind in title):picked.add(sku)
  if any(found) or full:
   chosen=(full & picked if any(found) else full) if full else picked
   if code:chosen&={code}
   if len(chosen)!=1:
    if not chosen and not code and len(found[0])<=1 and len(found[1])<=1 and len(found[2])<=1:
     w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return out(M['unavailable'].format(window=v),True)
    return out(F+M['one'])
   q=chosen.pop();o=q if m.get('offer')==q else None;b=original_budget or (m.get('budget') if o else None)
   terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else [])
 if not (q or again):return out(M['ask'])
'''
CASES='''
 fridge=dict(u,category='생활가전>생활가전-대형>냉장/냉동고',sku='G4e4eabdb',unit='fridge-s',name='[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급',list_price=649000,cost=403830)
 carrier=dict(fridge,sku='Ga2374a1e',unit='fridge-c',name='캐리어 모드비 MFNO122SKM1 김치 에디션 소형 냉장고 실버 메탈 122L 방문설치',cost=348063)
 units[:]=[carrier,fridge,dict(fridge,unit='fridge-s2')];mem={};locks={};X=('ask','냉장고',None,False)
 y=call('냉장고 있나요?',X,mem,locks);assert '298L' in y['reply'] and '122L' in y['reply'] and not locks,y
 s='삼성 298l로 하겠습니다. 서명 checkout 보내 주세요.';y=call(s,X,mem,locks);assert 'data' in y and set(locks)=={'fridge-s'},y
 pp=locks['fridge-s']['p'];assert (pp['item'],pp['claim'],pp['warranty_hours'],pp['private'])==('G4e4eabdb','A',72,True)
 for _ in range(2):assert call(s,X,mem,locks).get('data')==y['data'] and len(locks)==1
 for sn in ['rt31cg5624s9','298리터','삼성',fridge['name'].casefold()]:
  v=call(sn+'로 하겠습니다. 서명 checkout 보내 주세요.',X,{'item':'냉장고','offer':carrier['sku'].casefold(),'quote':['fridge-c',649000]},{});assert 'data' in v and '298L' in v['reply'],v
 for sn in ['삼성 122l','298l와 122l','캐리어 rt31cg5624s9','128l','냉장고']:
  assert 'data' not in call(sn+' 서명 checkout 보내 주세요.',X,{},{}),sn
 assert 'data' not in call('삼성 298l 모델명 알려 주세요',X,{},{})
 units[:]=[carrier];assert 'data' not in call(s,X,{},{});units[:]=[carrier,fridge];assert 'data' not in call(s,X,{},locks,'other')
 units[:]=[u]
'''
def prepare():
 src=read('logic');test=read('test')
 if sha(src)!='00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da':raise ValueError('not expected v10')
 s=src.decode();t=test.decode()
 s=replace(s,'def decide(',SELECT+'\ndef decide(')
 s=replace(s,"',s)\n detail=bool",r"|(?<![a-z])checkout(?![a-z])[^.?!\n]{0,16}(?:보내\s*주|주세|부탁|발급)',s)"+'\n detail=bool')
 s=replace(s,' q=code or (o if',' original_budget=b;q=code or (o if')
 s=replace(s,' if not (q or again):',' selecting=bool(buy or again) and not h(\'negative\')\n if not (q or again or selecting and any(refs(s))):')
 s=replace(s,' def match(u):',NARROW+' def match(u):')
 s=replace(s,' if buy or again:\n  A=[]'," if (buy or again) and not h('negative'):\n  A=[]")
 t=replace(t," g['verify']=lambda *a:False;",CASES+" g['verify']=lambda *a:False;")
 result={}
 for p,v in [('logic',s),('test',t)]:
  compile(v,p+'.py','exec');b=v.encode();(DATA/('response_v11_'+p+'.py')).write_bytes(b);result[p]=sha(b)
 return result

def run(a,k):
 if a=={'op':'prepare_v11'}:return prepare()
 p=a.get('part');o=a.get('offset',0)
 if p not in ('logic','test') or type(o)!=int or o<0:raise ValueError()
 b=read(p);s=base64.b64encode(zlib.compress(b,9)).decode() if a.get('packed') else b.decode();e=min(len(s),o+2900)
 return {'ok':True,'path':str(ROOT/(p+'.py')),'text':s[o:e],'sha256':sha(b),'next_offset':e if e<len(s) else None}
