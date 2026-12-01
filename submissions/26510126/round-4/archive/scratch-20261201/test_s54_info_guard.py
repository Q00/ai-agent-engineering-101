import json,re,time,math,uuid,fcntl,os
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=args.get('text',''); now=time.time()
  units=[u for u in inv.get('units',[]) if u.get('unit') not in locks and u.get('unit') not in held and (u.get('expires_at') is None or u['expires_at']>now)]
  def info(u):
   c=u.get('cost'); g=p.get(u.get('sku'),{}).get(u.get('grade'),{}); med=g.get('price') if isinstance(g,dict) else None
   if not isinstance(c,(int,float)):return None
   price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); ex=u.get('expires_at'); urgent=p.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(ex,(int,float)) and 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent
   cert=u.get('cert') or {}; cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; grade=cert.get('grade') if isinstance(cert,dict) else None
   return f"{u.get('name')} · 재고 {u.get('grade')}등급 · 인증서 등급 {grade or '미기재'} · 남은 기한 {((str(round((ex-now)/3600,1))+'시간') if isinstance(ex,(int,float)) else '미확인')} · {price:,} 크레딧"
  asked=[]
  for u in units:
   name=u.get('name','')
   for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',name):
    if len(w)>=2 and w in t and w not in {'등급','국내산','냉장','냉동','상품','재고','신선','프리미엄'} and w not in asked:asked.append(w)
  def multi_info():
   lines=[]
   for q in asked:
    found=[u for u in units if q in u.get('name','') and info(u)]
    if found:lines.append(q+' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(u) for u in found)))
   return '\n'.join(lines)
  clean=re.sub(r"다른\s*\S+.*?바꾸(?:지|진)\s*마\S*|조건 맞으면|없으면 없다고|남은 시간", "", t)
  short=bool(re.search(r"짧",clean))
  clean=re.sub(r"짧\S*", "", clean)
  if re.search(r"\b[2-9]\s*개",t):clean += " 조건"
  if re.search(r"\b[2-9]\s*개",t):clean += " 조건"
  if re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t) and not re.search(r"말고|제외|안 사고|이나|않|아닌|아니|금지|마세요|말아|보내지|발급하지|없이|없으면|신선|fresh|시간|일\s*(?:이상|이내)|유통기한\s*\d|소비기한\s*\d|\d[\d,]*\s*(?:원|크레딧)|예산|최대|최소|미개봉|인증|증명서|사이즈|무항생제|알레르기|이상|이하|미만|초과|조건|또는|거나|혹은|아니면|확인하고|확인 후|원\s*(?:까지|정도)",clean):
   def named(u):
    name=u.get('name',''); words=re.findall(r'[가-힣A-Za-z0-9]+',name)
    return bool(u.get('sku','') and u.get('sku') in t or name and (bool(re.search(r'생계란|계란|달걀',t)) and bool(re.search(r'계란|달걀',name)) or name in t or len(words)>=2 and all(w in t for w in words) or any(len(' '.join(words[i:j]))>=12 and ' '.join(words[i:j]) in t for i in range(len(words)) for j in range(i+3,len(words)+1))))
   matches=[u for u in units if named(u) and (not short or isinstance(u.get('expires_at'),(int,float)) and u['expires_at']-now>=43200) and info(u)]
   if len({u.get('sku') for u in matches})==1:
    path='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
    with open(path,'r+',encoding='utf8') as f:
     fcntl.flock(f,fcntl.LOCK_EX); L=json.load(f)
     for u in matches:
      uid=u.get('unit'); ex=u.get('expires_at'); g=u.get('grade'); c=u.get('cost')
      if not uid or uid in L or uid in held or g not in ('A','B','C') or not ((isinstance(ex,(int,float)) and ex>now) or (u.get('kind')=='goods' and ex is None)):continue
      grades=re.findall(r'([ABC])\s*(?:등급|(?=\d+\s*개))',t,re.I)
      if grades and (len(set(x.upper() for x in grades))!=1 or g.upper()!=grades[0].upper()):continue
      md=p.get(u.get('sku'),{}).get(g,{}); med=md.get('price') if isinstance(md,dict) else None
      price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); urgent=p.get('_urgent_units',{}).get(uid)
      if isinstance(ex,(int,float)) and 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent
      d=int(now); cid='co-'+uuid.uuid4().hex[:12]; Y={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':d,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':g}; Z=kit.sign_jwt(Y,'shop'); L[uid]=[cid,d]; f.seek(0);json.dump(L,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno())
      return {'reply':(multi_info()+'\n' if asked else '')+info(u)+(' · 정확한 소비기한 '+time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(ex+32400)) if isinstance(ex,(int,float)) else '')+' 결제서를 보내드립니다.'+''.join(' '+q+': '+(' / '.join(info(v) for v in units if q in v.get('name','') and info(v)) or '판매 가능 재고가 확인되지 않았습니다') for q in re.findall(r'([가-힣A-Za-z0-9]{2,})\s*재고도',t))+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed','data':{'checkout_jwt':Z,'payload':Y}}
  terms=re.findall(r'[가-힣A-Za-z0-9]{2,}',t)
  stop={'등급','재고','상품','상품명','가격','기한','수량','상태','소량','소포장','아내','가족','정도','가능','확인','서명','결제서','안내','국내산','냉장','냉동','실제','조건','크레딧','판매','있는지'}
  terms=[w for w in terms if w not in stop and not re.fullmatch(r'\d+[a-zA-Z]*',w)]
  exactsku=re.findall(r'G[0-9a-fA-F]{8}',t)
  if exactsku: lines=[info(u) for u in units if u.get('sku') in exactsku]
  else: lines=[info(u) for u in units if any((w in u.get('name','') or u.get('name','') and any(len(n)>=2 and (w==n or w.startswith(n)) for n in re.findall(r'[가-힣]{2,}',u.get('name','')))) for w in terms)]
  lines=[x for x in lines if x][:8]
  return {'reply':'조건을 확인해 주세요. '+ ('\n'.join(lines) if lines else '요청 상품의 판매 가능 재고를 확인하지 못했습니다.')+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:return {'reply':'재고와 결제 가능 여부를 확인하지 못했습니다.','state':'completed'}
