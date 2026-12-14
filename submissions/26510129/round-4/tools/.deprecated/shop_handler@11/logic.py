import httpx,json,re,datetime
WORDS=['우유','두유','요거트','두부','계란','달걀','세탁세제','세제','치약','라면','빵','과일','채소','돼지고기','소고기','고기','생선','김치','반찬','커피','과자','생수','휴지','즉석식품','쌀']
def ts(x):
 try:return float(x)
 except (ValueError,TypeError):
  try:return datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
  except Exception:return None
def run(a,kit):
 t=str(a.get('text') or '')
 if any(w in t for w in ['환불','고장','파손','깨졌','결제','미정산','보증']):return {'defer':True}
 try:
  now=ts(httpx.get(kit.market+'/api/restock',timeout=8).json()['now']);r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json()['units']
  with open('plan.json',encoding='utf8') as f:plan=json.load(f)
  if now is None:raise ValueError()
 except Exception:return {'reply':'죄송합니다. 지금 재고를 확인할 수 없습니다. 잠시 뒤 다시 문의해 주세요.','state':'completed'}
 if re.search(r'말고|빼고|아니고|아니라|필요\s*없',t):return {'reply':'죄송합니다. 요청하신 품목을 정확히 확인하기 어렵습니다. 원하시는 품목 하나를 다시 말씀해 주세요.','state':'completed'}
 general=bool(re.search(r'뭐\s*(팔|있)|무엇.*(팔|있)|어떤.*(팔|있)|재고\s*목록',t));matches=[]
 for sku,p in plan.items():
  hits=[t.find(w) for w in [sku]+p.get('words',[]) if w and w in t]
  if hits or general:matches.append((min(hits) if hits else 0,sku,p))
 matches.sort(key=lambda x:x[0]);lines=[]
 for _,sku,p in matches:
  arr=[]
  for u in units:
   if u.get('sku')!=sku:continue
   ex=ts(u.get('expires_at'));g=str(u.get('grade','')).upper();price=p.get('price',{}).get(g)
   if ex is not None and ex<=now:continue
   if price is None:continue
   arr.append(({'A':0,'B':1,'C':2}.get(g,3),u,ex,g,price))
  arr.sort(key=lambda x:x[0]);name=p.get('short',sku)
  if arr:
   _,u,ex,g,price=arr[0]
   if g=='C' and re.search(r'C등급.{0,30}(않|안|제외|싫)',t):lines.append(name+': C등급뿐입니다.');continue
   lines.append('%s / %s등급 / 남은 %s시간 / %s크레딧 / 재고 %d개'%(name,g,round((ex-now)/3600,1) if ex is not None else '미상',price,len(arr)))
  elif not general:lines.append(name+': 지금 없습니다.')
 hits=[]
 for w in sorted(WORDS,key=len,reverse=True):
  for m in re.finditer(re.escape(w),t):
   if any(m.start()>=i and m.end()<=j for i,j in hits):continue
   hits.append((m.start(),m.end()))
   if not any(w in p.get('words',[]) or w in p.get('short','') for _,_,p in matches):
    lines.append(w+': 지금 없습니다.')
    if not kit.testing:
     with open('unmet_requests.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'at':now,'word':w,'from':a.get('claimed_from')},ensure_ascii=False)+'\n')
 if not lines:lines=['말씀하신 품목을 확인하지 못했습니다. 품목명을 다시 말씀해 주세요.']
 return {'reply':'\n'.join(lines)+'\n죄송합니다. 현재 결제서 발급을 점검 중입니다.','state':'completed'}
