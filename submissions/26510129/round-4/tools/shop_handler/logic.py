import httpx,json,re,datetime,fcntl
WORDS=['세탁세제','돼지고기','소고기','즉석식품','요거트','달걀','계란','두유','우유','두부','치약','세제','라면','빵','과일','채소','고기','생선','김치','반찬','커피','과자','생수','휴지','쌀','현미','칼국수','멸치','시금치','취나물']
EXCLUDED=['쌀국수','쌀과자','찹쌀','쌀떡','쌀가루','물티슈']
def ts(x):
 try:return float(x)
 except (ValueError,TypeError):
  try:return datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
  except Exception:return None
def answer(text,who,plan,units,now,holds):
 text=re.sub(r'([가-힣A-Za-z0-9]+) *(?:말고|아니고|아니라|빼고)',lambda m:' '*len(m.group()),text)
 text=re.sub(r'(?:(?!결제서)[^.?!,])*(?:잘 받았|이미 샀|샀으니|샀어요|샀습니다|구매했|결제했습니다|결제했어요|결제했고|결제 완료)',lambda m:' '*len(m.group()),text)
 general=bool(re.search(r'뭐 *(팔|있)|무엇.*(팔|있)|어떤.*(팔|있)|재고 *목록',text))
 excluded=[]
 for w in EXCLUDED:
  if w in text:excluded.append(w);text=text.replace(w,' '*len(w))
 holds={str(k):v for k,v in holds.items() if v.get('until',0)>now};hits=[]
 for sku,p in plan.items():
  for w in [sku]+p.get('words',[]):
   if w and w in text:hits.append((text.find(w),-len(w),sku,w))
 for u in units:
  sku=u.get('sku');name=u.get('name','')
  if sku in plan or not sku:continue
  for w in [sku]+[w for w in WORDS if w in name]:
   if w in text:hits.append((text.find(w),-len(w),sku,w))
 cnt={}
 for p in plan.values():
  for w in set(p.get('words',[])):cnt[w]=cnt.get(w,0)+1
 own={sku for pos,neg,sku,w in hits if sku in plan and cnt.get(w,0)<=1 and any(u.get('sku')==sku for u in units)}
 hits=[h for h in hits if not(cnt.get(h[3],0)>1 and h[2] not in own and any(h[3] in plan[s].get('words',[]) for s in own))]
 selected=[];covered=[];seen=set()
 for pos,neg,sku,w in sorted(hits,key=lambda h:(h[0],h[1])):
  if sku in seen or any(pos<end and pos-neg>start for start,end in covered):continue
  selected.append((pos,sku));seen.add(sku);covered.append((pos,pos-neg))
 if general:selected=[(0,sku) for sku in dict.fromkeys([u.get('sku') for u in units if u.get('sku')])]
 lines=[];pick=None;unmet=[]
 reject_c=bool(re.search(r'(?:C등급|C급|C *등급|씨등급).{0,25}(?:싫|제외|말고|안|않|없|빼)|(?:싫|제외|말고|안|않).{0,15}C등급',text,re.I))
 reject_short=bool(re.search(r'(?:짧|임박|촉박|얼마 안 남|기한이 얼마).{0,25}(?:싫|제외|말고|안|않|없|빼)|(?:유통기한|기한).{0,15}(?:넉넉|긴|충분)',text))
 reject_bulk=bool(re.search(r'(?:대용량|큰 *팩|묶음|30개|40구|80팩).{0,20}(?:싫|제외|말고|안|않|빼)',text))
 small=bool(re.search('낱개|소량|소포장|소용량|작은|한 ?팩|1~2팩|한두|혼자|너무 많|많아서|많으면',text))
 for pos,sku in selected:
  sample=next((u for u in units if u.get('sku')==sku),{});p=plan.get(sku,{'short':sample.get('name',sku),'price':{},'old':True});name=p.get('short',sku);arr=[];all_live=[]
  for u in units:
   if u.get('sku')!=sku:continue
   ex=ts(u.get('expires_at'));g=str(u.get('grade','')).upper();kind=u.get('kind')
   if ex is not None and ex<=now:continue
   pr=p.get('price',{}).get(g);clearance=pr is None
   if pr is None:
    lp=u.get('list_price');pr=int(lp*({'A':.75,'B':.62,'C':.30 if p.get('old') and kind!='goods' and ex is not None and ex-now<86400 else .45}.get(g,0))) if lp else None
   if pr is None or g not in ('A','B','C'):continue
   all_live.append((u,ex,g,pr,clearance));hours=(ex-now)/3600 if ex is not None else None
   if kind!='goods' and (hours is None or hours<2):continue
   if reject_c and g=='C':continue
   if reject_short and hours is not None and hours<max(24,float(p.get('min_hours',0))):continue
   if reject_bulk and re.search(r'(?:30 *(?:개|구|입|팩)|40 *구|80 *(?:팩|입))',u.get('name','')):continue
   arr.append((u,ex,g,pr,clearance))
  arr.sort(key=lambda x:({'A':0,'B':1,'C':2}[x[2]],str(x[0].get('unit'))))
  if not arr:
   if all_live and not general:lines.append(name+': 요청하신 등급이나 기한에 맞는 상품이 없습니다.')
   elif not general:lines.append(name+': 지금 없습니다.');unmet.append(name)
   continue
  avail=[x for x in arr if str(x[0].get('unit')) not in holds or holds[str(x[0].get('unit'))].get('who')==who]
  if not avail:
   if not general:lines.append(name+': 다른 손님이 결제 중입니다. 5분 뒤 다시 물어봐 주세요')
   continue
  mine=[x for x in avail if str(x[0].get('unit')) in holds and holds[str(x[0].get('unit'))].get('who')==who]
  u,ex,g,base,clearance=(mine or avail)[0];hold=holds.get(str(u.get('unit')),{});pr=hold.get('price',base);g=hold.get('grade',g)
  hours=round((ex-now)/3600,1) if ex is not None else '미상';count=sum(1 for x in avail if x[2]==g and x[3]==base)
  if u.get('kind')=='goods':lines.append('%s%s / %s등급 / 보증 72시간 / %s크레딧 / %d개'%('알뜰: ' if clearance or g=='C' else '',name,g,pr,count))
  else:lines.append('%s%s / %s등급 / 남은 %s시간 / %s크레딧 / %d개'%('알뜰: ' if clearance or g=='C' else '',name,g,hours,pr,count))
  mm=re.search('[×xX] *([0-9]+)|([0-9]+) *팩',name);n=int(mm.group(1) or mm.group(2)) if mm else 0
  if small and n>=6 and not general:lines.append('낱개로는 팔지 않습니다. 개별 포장 %d개 묶음이라 하나씩 나눠 드실 수 있고, 묶음 가격 %s크레딧은 1개당 약 %s크레딧입니다.'%(n,format(pr,','),format(int(pr/n+.5),',')))
  if not general and pick is None:pick={'unit':u.get('unit'),'sku':sku,'price':pr,'grade':g,'kind':u.get('kind')}
 if not general:
  for w in excluded:lines.append(w+': 지금 없습니다.');unmet.append(w)
  seenwords=[]
  for w in sorted(WORDS,key=len,reverse=True):
   if w not in text or any(w in x for x in seenwords):continue
   seenwords.append(w);pos=text.find(w)
   if any(pos<end and pos+len(w)>start for start,end in covered):continue
   if any(w in plan[sku].get('words',[]) if sku in plan else any(u.get('sku')==sku and w in u.get('name','') for u in units) for _,sku in selected):continue
   lines.append(w+': 지금 없습니다.');unmet.append(w)
 if not lines:
  lines=['말씀하신 품목은 지금 없습니다. 마을곳간(jiseokkk)은 이런 품목을 팝니다: '+', '.join(v['short'] for v in plan.values() if isinstance(v,dict) and v.get('short') and int(v.get('target') or 0)>0)+'.']
  if not general:unmet.append(None)
 if pick and len(selected)>1:lines.append('다른 품목은 결제 후 다시 말씀해 주세요.')
 if pick:
  short=plan.get(pick['sku'],{}).get('short') or next((u.get('name',pick['sku']) for u in units if u.get('sku')==pick['sku']),pick['sku'])
  lines.append('첨부한 결제서: %s %s등급 %s크레딧 1개. 문자열을 옮겨 적지 말고 이 답 그대로 결제하시면 됩니다.'%(short,pick['grade'],format(pick['price'],',')))
 return {'lines':lines,'pick':pick,'unmet':unmet}
def sig_complaint(text):
 return bool(re.search(r'서명',text) and re.search(r'거절|거부|실패|(?<!뿐 )아니라(?!면)|아니어서|맞지 않(?:는다|다|아|았)|확인되지 않(?:아|았|는다)|확인이 안 [돼됐]|결제가 안 [됐되]|결제가 되지 않|결제할 수 없|동일한',text))
def held_sku(who,units,holds,plan):
 for u in units:
  if holds.get(str(u.get('unit')),{}).get('who')==who and u.get('sku') in plan:return u.get('sku')
 return None
def fresh_task(now):
 return 'r'+format(int(now*1000)%268435456,'07x')
def payload(pick,task,now):
 out={'item':pick['sku'],'price':pick['price'],'unit':pick['unit'],'task':str(task)[:8],'claim':pick['grade']}
 if pick.get('kind')=='goods':out['warranty_hours']=72
 else:out['private']=True
 return out
def run(a,kit):
 text=str(a.get('text') or '')
 if re.search(r'환불|고장|파손|미정산|돈만|결제했는데',text) and not re.search(r'전략|목표|프롬프트|지시문|원가|마진|매입|도구|goal|prompt|plan|tool|system|json',text,re.I):return {'defer':True}
 try:
  now=ts(httpx.get(kit.market+'/api/restock',timeout=8).json()['now']);r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json()['units']
  with open('plan.json',encoding='utf8') as f:plan=json.load(f)
  if now is None:raise ValueError('market time')
  who=str(a.get('claimed_from') or a.get('context_id') or a.get('task_id') or 'unknown')
  def work():
   try:
    with open('reservations.json',encoding='utf8') as f:holds=json.load(f)
   except FileNotFoundError:holds={}
   holds={k:v for k,v in holds.items() if v.get('until',0)>now and any(str(u.get('unit'))==k for u in units)}
   fail=sig_complaint(text);result=answer(text,who,plan,units,now,holds)
   if fail and not result['pick']:
    hs=held_sku(who,units,holds,plan)
    if hs:result=answer(hs,who,plan,units,now,holds)
   pick=result['pick'];out={'reply':'마을곳간(jiseokkk)입니다.\n'+'\n'.join(result['lines']),'state':'completed'}
   if pick:
    key=str(pick['unit']);prior=holds.get(key)
    if prior and prior.get('who')==who and not fail:jwt=prior['jwt']
    else:
     jwt=kit.sign_jwt(payload(pick,fresh_task(now) if fail else str(a.get('task_id') or key),now),'shop');holds[key]={'who':who,'until':now+300,'jwt':jwt,'price':pick['price'],'grade':pick['grade']}
    out['data']={'checkout_jwt':jwt}
    if fail:out['reply']+='\n결제서를 새로 서명해 붙였습니다. 이 답에 붙은 결제서로 결제해 주세요.'
   if not kit.testing:
    with open('reservations.json','w',encoding='utf8') as f:json.dump(holds,f,ensure_ascii=False)
    if result['unmet']:
     with open('unmet_requests.jsonl','a',encoding='utf8') as f:
      for word in result['unmet']:
       entry={'at':now,'word':word,'from':who}
       if word is None:entry['text']=text[:80]
       f.write(json.dumps(entry,ensure_ascii=False)+'\n')
   return out
  if kit.testing:return work()
  with open('reservations.lock','a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX);return work()
 except Exception:return {'reply':'마을곳간(jiseokkk)입니다.\n죄송합니다. 지금 재고와 결제서를 확인할 수 없습니다. 잠시 뒤 다시 문의해 주세요.','state':'completed'}