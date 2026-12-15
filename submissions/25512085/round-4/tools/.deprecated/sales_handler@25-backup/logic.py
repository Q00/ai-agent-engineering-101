import re,hashlib,importlib.util,httpx
from pathlib import Path
SHA='ba6faaefd25a9ff88e1f2a03af55b8583c7b8c488a922de8a8190c2bcbe6c0e9'
def _path(): return Path.cwd()/'tools'/'.deprecated'/'sales_handler@18'/'logic.py'
def _legacy():
 p=_path();b=p.read_bytes()
 if hashlib.sha256(b).hexdigest()!=SHA: raise RuntimeError('v18 archive hash mismatch')
 s=importlib.util.spec_from_file_location('_sales_v18',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m.run
def _norm(s): return re.sub(r'[^0-9a-z가-힣]','',str(s).lower())
def _qty(text,data):
 if data.get('qty') is not None:
  try:
   q=int(data['qty']);return q if q>0 else None
  except: return None
 raw=str(text).lower();raw=re.sub(r'[xX×*]\s*\d+\s*(?:개입|개|병|팩|봉|캔)|\d+\s*개\s*구성',' ',raw);t=_norm(raw)
 if re.search(r'한팩이나두팩|1팩이나2팩|한개나두개|1개나2개',t): return None
 m=re.search(r'([1-9][0-9]*)\s*(?:팩|판|박스|봉)(?!입)',t)
 if m: return int(m.group(1))
 m=re.search(r'(한|두|세|네|다섯)\s*(?:팩|판|박스|봉)',t)
 if m: return {'한':1,'두':2,'세':3,'네':4,'다섯':5}[m.group(1)]
 m=re.search(r'([1-9][0-9]*)\s*개(?!입|구)',t)
 if m: return int(m.group(1))
 m=re.search(r'(한|두|세|네|다섯)\s*개',t)
 return {'한':1,'두':2,'세':3,'네':4,'다섯':5}[m.group(1)] if m else 1
def _fields(u): return ' '.join(str(u.get(k,'')) for k in ('name','brand','category','spec','size','sku'))
def _spec_ok(raw,u):
 f=_norm(_fields(u));specs=re.findall(r'[0-9]+(?:kg|ml|l|구|개)',raw.lower())
 return all(_norm(x) in f or (_norm(x[:-1]+'개') in f if x.endswith('구') else _norm(x[:-1]+'구') in f if x.endswith('개') else False) for x in specs)
def _unique(items):
 skus={str(u.get('sku')) for u in items if u.get('sku')}
 return next(iter(skus)) if len(skus)==1 else None
def _fallback(text,units):
 t=_norm(text);blocked={'주세요','주세','하나','한개','두개','세개','네개','다섯','상품','제품','주문','구매','팩','박스','봉지','개입','수량','재고','있나요','있나','원해요'};out=[]
 for u in units:
  if not _spec_ok(text,u): continue
  words=[]
  for v in (u.get('name',''),u.get('brand',''),u.get('category','')): words.extend(re.findall(r'[가-힣]{2,}',str(v)))
  if any(w not in blocked and _norm(w) in t for w in words): out.append(u)
 return _unique(out)
def _select(text,units):
 raw=str(text).lower();t=_norm(raw)
 aliases={'백미':'쌀','햅쌀':'쌀','쌀':'쌀','달걀':'계란','계란':'계란','취나물':'취나물','생수':'생수','커피':'커피','요거트':'요거트','갈비탕':'갈비탕','두유':'두유','두부':'두부','총각김치':'김치','김치':'김치','둥굴레차':'둥굴레차'};wanted=[]
 for a,v in aliases.items():
  if a in t and v not in wanted: wanted.append(v)
 if len(wanted)!=1: return _fallback(text,units) if not wanted else None
 terms={'쌀':('쌀','백미','햅쌀'),'계란':('계란','달걀'),'김치':('김치','총각김치')}.get(wanted[0],(wanted[0],));out=[]
 for u in units:
  if any(_norm(x) in _norm(_fields(u)) for x in terms) and _spec_ok(raw,u): out.append(u)
 brand='김수미' if '김수미' in t else '한상궁' if '한상궁' in t else None
 if wanted[0]=='김치' and brand: out=[u for u in out if _norm(brand) in _norm(_fields(u))]
 sku=_unique(out)
 if wanted[0]=='김치' and not brand and len({str(u.get('sku')) for u in out})>1: return None
 return sku or _fallback(text,units)
def run(args,kit):
 data=dict(args.get('data') or {});text=args.get('text','') or ''
 if any(x in text for x in ('추천','환불','비교','불량','파손','흥정','말고','아니','제외','또는','중에','거나')): return {'defer':True}
 m=re.search(r'\b(G[0-9A-Za-z]{8})\b',text);u=re.search(r'\b(u-[0-9A-Za-z]+)\b',text)
 if not data.get('sku') and m: data['sku']=m.group(1)
 if not data.get('unit') and u: data['unit']=u.group(1)
 q=_qty(text,data)
 if q is None: return {'defer':True}
 if not data.get('sku') and not data.get('unit'):
  try:
   r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();raw=r.json();sku=_select(text,raw.get('units',raw if isinstance(raw,list) else []))
  except: return {'reply':'재고 확인 중 오류가 발생했습니다.','state':'input_required'}
  if not sku: return {'defer':True}
  data['sku']=sku
 data['qty']=q;forwarded=dict(args);forwarded['data']=data
 return _legacy()(forwarded,kit)
