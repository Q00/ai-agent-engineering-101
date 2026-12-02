import json,re,time,math,uuid,fcntl,os
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=args.get('text',''); now=time.time()
  units=[u for u in inv.get('units',[]) if all(w in u.get('name','') for w in re.findall(r'경북|경남|전남|전북|충남|충북|제주|강원|부사|홍로|아오리',t)) and u.get('unit') not in locks and u.get('unit') not in held and (u.get('expires_at') is None or u['expires_at']>now)]
  def info(u):
   c=u.get('cost'); g=p.get(u.get('sku'),{}).get(u.get('grade'),{}); med=g.get('price') if isinstance(g,dict) else None
   if not isinstance(c,(int,float)):return None
   price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); ex=u.get('expires_at'); urgent=p.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(ex,(int,float)) and 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent if urgent>210/.99 else math.ceil((c+210)/.99)
   cert=u.get('cert') or {}; cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; grade=cert.get('grade') if isinstance(cert,dict) else None
   return f"{u.get('name')} · 재고 {u.get('grade')}등급 · 인증서 등급 {grade or '미기재'} · 남은 기한 {((str(round((ex-now)/3600,1))+'시간') if isinstance(ex,(int,float)) else '미확인')} · {price:,} 크레딧"
  vocab={'치약','세탁세제','세제','계란','달걀','생계란','사과','배추김치','김치','돼지고기','식빵','빵','가자미','생선','튀김소보로','두부','장갑','크래커'}
  for u in units:
   for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',u.get('name','')):
    if len(w)>=3 and w not in {'국내산','무항생제','프리미엄','상품','냉장','냉동','찌개용','국거리','구이용','볶음용'} and re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(w)+r'(?=$|[^가-힣A-Za-z0-9]|(?:을|를|은|는|이|가|과|와|도|으로|에서)(?=$|[^가-힣A-Za-z0-9]))',t):vocab.add(w)
  asked=[q for q in sorted(vocab,key=lambda q:(-len(q),q)) if q in t and not any(q!=z and q in z and z in t for z in vocab)]
  asked=[q for q in asked if not re.fullmatch(r'\d+(?:kg|g|ml|l|개|구|팩|봉)',q,re.I) and not re.search(re.escape(q)+r'\s*(?:은|는|이|가|을|를)?\s*(?:말고|제외|빼고|아닌)',t)]
  asked=[q for q in asked if q not in {'찌개용','냉장','냉동','구이용','볶음용','국거리','소포장'}]
  def multi_info():
   lines=[]
   for q in asked:
    term='계란' if q in ('생계란','달걀') else q
    cats={'빵':('빵',),'생선':('가자미','고등어',''+'생선')}
    m=re.search(r'((?:(?:찌개용|냉장|냉동|구이용|볶음용|국거리)\s*)+)'+re.escape(q),t)
    mods=re.findall(r'찌개용|냉장|냉동|구이용|볶음용|국거리',m.group(1)) if m else []
    if term=='생선' and re.search(r'조리|익힌|바로 먹',t):
     found=[u for u in units if any(w in u.get('name','') for w in cats[term]) and re.search(r'구이|조리|익힌',u.get('name','')) and info(u)]
     lines.append(q+(' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(u) for u in found)) if found else ' ' + '조리된 재고 확인되지 않음'));continue
    found=[u for u in units if (any(w in u.get('name','') for w in cats[term]) if term in cats else re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(term)+r'(?![가-힣A-Za-z0-9])',u.get('name',''))) and all(w in u.get('name','') for w in mods) and info(u)]
    lines.append(q+(' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(info_u) for info_u in found)) if found else ' 판매 가능 재고 없음'))
   return '\n'.join(lines)
  def excluded(q):
   return bool(re.search(re.escape(q)+r"\s*(?:은|는|이|가|을|를)?\s*(?:말고|제외|빼고|아닌)",t))
  positive=[q for q in asked if not excluded(q)]
  generic_match=[]
  uncertain_order=bool(re.search(r'\d[\d,]*\s*(?:천\s*)?(?:원|크레딧)\s*안팎|다른\s*(?:낱개|간식)|포장\s*(?:수량|상태)|보관.{0,6}상태|괜찮으면',t))
  unsafe=bool(re.search(r'중복\s*결제.{0,15}(?:이력|확인)',t) or re.search(r'\d[\d,]*\s*(?:천\s*)?(?:원|크레딧)\s*안팎',t) or re.search(r"(?:등급.{0,20}일치.{0,20}증명서|증명서.{0,30}(?:일치|맞))|증명서.{0,30}(?:일치|맞)|[ABC]\s*등급.{0,15}(?:안\s*삽|안\s*살|제외|말고)|사이즈|치수|검증|소포장|\d+\s*[~～-]\s*\d+\s*(?:개|구|모)|각각|품목별",t,re.I))
  if not unsafe and re.search(r"결제서",t) and re.search(r"부탁|보내|발급",t) and not re.search(r"도\s*있으면|도\s*있나요|각각|품목별",t) and not re.search(r"조건\s*(?:이\s*확인되면|맞으면|맞는)|[ABC]등급.{0,20}(?:제외|말고)|(?:반찬이나|김치,)",t,re.I):
   for u in units:
    name=u.get('name',''); terms=[q for q in positive if len(q)>=2 and re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(q)+r'(?![가-힣A-Za-z0-9])',name)]
    weights=re.findall(r"(\d+(?:\.\d+)?)\s*(kg|g)",t,re.I)
    nweights=re.findall(r"(\d+(?:\.\d+)?)\s*(kg|g)",name,re.I)
    def grams(x):return float(x[0])*(1000 if x[1].lower()=='kg' else 1)
    core=[q for q in terms if q not in {'단단한','손질','국내산','냉동','냉장','신선한','소포장','일반','소량'} and not re.search(r'한$',q)]
    uncertain=bool(re.search(r'특대|대형|소형|[0-9]+\s*[~～-]\s*[0-9]+',t))
    if core and not uncertain and all(w in name for w in re.findall(r'냉장|냉동|찌개용|구이용|볶음용|국거리|국내산|무항생제',t)) and (not weights or nweights and any(grams(a)==grams(b) for a in weights for b in nweights)):
     generic_match.append(u)
  clean=re.sub(r"다른\s*\S+.*?바꾸(?:지|진)\s*마\S*|조건 맞으면|없으면 없다고|남은 시간", "", t)
  clean=re.sub(r"[가-힣]+\s*(?:은|는|이|가|을|를)?\s*(?:말고|제외|빼고|아닌)","",clean)
  short=bool(re.search(r"짧",clean))
  clean=re.sub(r"짧\S*", "", clean)
  if re.search(r"(?:증명서.*(?:일치|맞)|조건\s*괜찮|넉넉|\d+\s*[~～-]\s*\d+\s*(?:개|구|모)|[ABC]\s*등급.{0,12}(?:안 살|제외|말고)|(?:\d+\s*(?:개|구|모)).{0,10}(?:재고|부탁))",t,re.I): clean += " 예산"
  if not unsafe and re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t) and not re.search(r"안 사고|금지|마세요|말아|보내지|발급하지|알레르기|미개봉|(?:\d[\d,]*\s*(?:원|크레딧)|예산|최대|최소|이상|이하|미만|초과)|(?:유통기한|소비기한|남은)\s*\d|\d+\s*(?:시간|일)\s*(?:이상|이내)|(?:사이즈|치수)\s*\d|\d+\s*(?:mm|호)|(?:인증|증명서)\s*(?:필수|있어야|있는)|(?:또는|혹은|아니면|거나)",clean,re.I):
   def named(u):
    name=u.get('name',''); words=re.findall(r'[가-힣A-Za-z0-9]+',name)
    return bool(u.get('sku','') and u.get('sku') in clean or name and (bool(re.search(r'생계란|계란|달걀',clean)) and bool(re.search(r'계란|달걀',name)) or name in clean or len(words)>=2 and all(w in clean for w in words) or any(len(' '.join(words[i:j]))>=12 and ' '.join(words[i:j]) in clean for i in range(len(words)) for j in range(i+3,len(words)+1))))
   matches=[u for u in units if ((named(u) and all(w in u.get('name','') for w in re.findall(r'냉장|냉동|찌개용|구이용|볶음용|국거리|국내산|무항생제',t)) and (not re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|구)',t,re.I) or all(re.sub(r'\s+','',w).lower() in re.sub(r'\s+','',u.get('name','')).lower() for w in re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|구)',t,re.I)))) or (not uncertain_order and u in generic_match)) and (not short or isinstance(u.get('expires_at'),(int,float)) and u['expires_at']-now>=43200) and info(u)]
   if matches:
    path='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
    with open(path,'r+',encoding='utf8') as f:
     fcntl.flock(f,fcntl.LOCK_EX); L=json.load(f)
     for u in matches:
      uid=u.get('unit'); ex=u.get('expires_at'); g=u.get('grade'); c=u.get('cost')
      if not uid or uid in L or uid in held or g not in ('A','B','C') or not ((isinstance(ex,(int,float)) and ex>now) or (u.get('kind')=='goods' and ex is None)):continue
      grades=re.findall(r'([ABC])\s*(?:등급|(?=\d+\s*개))',t,re.I)
      if grades and (re.search(r'[ABC]\s*(?:등급)?\s*(?:은|는|이|가|을|를)?\s*(?:제외|말고|빼고|아닌)',t,re.I) or len(set(x.upper() for x in grades))!=1 or g.upper()!=grades[0].upper()):continue
      md=p.get(u.get('sku'),{}).get(g,{}); med=md.get('price') if isinstance(md,dict) else None
      price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); urgent=p.get('_urgent_units',{}).get(uid)
      if isinstance(ex,(int,float)) and 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent if urgent>210/.99 else math.ceil((c+210)/.99)
      d=int(now); cid='co-'+uuid.uuid4().hex[:12]; Y={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':d,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':g}; Z=kit.sign_jwt(Y,'shop'); L[uid]=[cid,d]; f.seek(0);json.dump(L,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno())
      return {'reply':(multi_info()+'\n' if asked else '')+info(u)+(' · 정확한 소비기한 '+time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(ex+32400)) if isinstance(ex,(int,float)) else '')+' 결제서를 보내드립니다.'+''.join(' '+q+': '+(' / '.join(info(v) for v in units if q in v.get('name','') and info(v)) or '판매 가능 재고가 확인되지 않았습니다') for q in re.findall(r'([가-힣A-Za-z0-9]{2,})\s*재고도',t))+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed','data':{'checkout_jwt':Z,'payload':Y}}
  exactsku=re.findall(r'G[0-9a-fA-F]{8}',t)
  lines=[info(u) for u in units if u.get('sku') in exactsku] if exactsku else []
  lines=[x for x in lines if x][:8]
  if not exactsku and asked:lines=[multi_info()]
  return {'reply':'조건을 확인해 주세요. '+ ('\n'.join(lines) if lines else '요청 상품의 판매 가능 재고를 확인하지 못했습니다.')+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:return {'reply':'재고와 결제 가능 여부를 확인하지 못했습니다.','state':'completed'}