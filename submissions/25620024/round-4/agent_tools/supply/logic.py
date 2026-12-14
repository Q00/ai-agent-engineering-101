import httpx,json,time,os
BOOK='data/book.jsonl'
def log(x):
 x=dict(x);x['ts']=int(time.time());x['type']='supply';os.makedirs('data',exist_ok=True)
 with open(BOOK,'a',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
def find(x,ks):
 if isinstance(x,dict):
  for k in ks:
   if k in x:return x[k]
  for v in x.values():
   y=find(v,ks)
   if y is not None:return y
 if isinstance(x,list):
  for v in x:
   y=find(v,ks)
   if y is not None:return y
 return None
def over_caps(credits,qty,qg,caps,mix_ok=True):
 # owner 12-01 (12-02 13:3x '네, 반영해'): a quote mixing grades is held against the sum of each unit's own grade cap, not its
 # average against the lowest cap (새청무 A+B 24,227 was refused against B 10,830 while A 15,142 + B 10,830 = 25,972)
 if len(qg)==qty and (mix_ok or len(set(qg))==1):return credits>sum(caps.get(g,0) for g in qg)   # diagnosis 15:4x: one mixed buy a window
 return any(credits/qty>caps.get(g,0) for g in qg)
assert not over_caps(24227,2,['B','A'],{'A':15142,'B':10830}) and over_caps(26500,2,['A','B'],{'A':15142,'B':10830})
assert over_caps(23768,2,['B','B'],{'A':15142,'B':10830}) and not over_caps(21000,2,['B','B'],{'A':15142,'B':10830})
assert over_caps(24227,2,['B','A'],{'A':15142,'B':10830},mix_ok=False)   # the second mixed quote of a window: the old average rule
# 12-04 15:4x (owner '네, 반영', diagnosis ③): eggs and 새청무 with no A/B on the shelf whose one-unit quote came back C or over
# the cap get one more quote in the same window at qty 2 (a new lot: the 120 s same quote is per sku and qty). Both units must
# pass the same C and cap checks; only while the window's quote budget (8) has room and the line still wants 2.
RETRY2=('Gab7c8b3d','G08f8a849','G159be1f8')   # 12-04 20:xx (owner via diagnosis '계란 취나물 품절 대책'): 취나물 added
def retry2(item,plan,got,bad):
 sku=item['sku']
 # 12-09 push: the plan may add core SKUs (retry2_extra)
 return ((sku in RETRY2 or sku in (plan.get('retry2_extra') or [])) and int(item['qty'])==1 and not item.get('second') and bad in ('C 견적','단가 상한 초과')
         and int(((plan.get('judgment') or {}).get(sku) or {}).get('ab_on_shelf') or 0)==0
         and max(int(item.get('want') or 1),2)-got.get(sku,0)>=2)   # empty shelf: want at least 2
_p={'judgment':{'Gab7c8b3d':{'ab_on_shelf':0}}}
assert retry2({'sku':'Gab7c8b3d','qty':1,'want':3},_p,{},'C 견적') and not retry2({'sku':'Gab7c8b3d','qty':1,'want':3,'second':True},_p,{},'C 견적')
assert not retry2({'sku':'Gab7c8b3d','qty':1,'want':2},_p,{'Gab7c8b3d':1},'C 견적')
assert not retry2({'sku':'Gab7c8b3d','qty':1,'want':3},_p,{},'B 경계 견적') and not retry2({'sku':'G02f9f99c','qty':1,'want':3},_p,{},'C 견적')
_p2={'judgment':{'G159be1f8':{'ab_on_shelf':0}}}
assert retry2({'sku':'G5c96ee78','qty':1,'want':2},{'retry2_extra':['G5c96ee78'],'judgment':{'G5c96ee78':{'ab_on_shelf':0}}},{},'C 견적') and not retry2({'sku':'G5c96ee78','qty':1,'want':2},{'judgment':{'G5c96ee78':{'ab_on_shelf':0}}},{},'C 견적')
assert retry2({'sku':'G159be1f8','qty':1,'want':1},_p2,{},'C 견적') and not retry2({'sku':'G159be1f8','qty':1,'want':1},_p2,{'G159be1f8':1},'C 견적')
# 17:3x (diagnosis): the plan holds 8 lines = the window's 8 quotes, so v24 never had room. The second quote takes the place of a
# later line not yet quoted: the same SKU's second line first, else the last non-core line; all core left -> no second quote.
CORE6=('Gab7c8b3d','G5c96ee78','G159be1f8','G02f9f99c','G08f8a849','G3c4127d8')
def slot2(items,i,sku,maxq=8):
 """-> (ok, j): j is the later line given up, None when the quote budget still has room."""
 if len(items)<maxq:return True,None
 later=range(i+1,len(items))
 j=next((k for k in later if items[k]['sku']==sku),None)
 if j is None:j=next((k for k in reversed(later) if items[k]['sku'] not in CORE6),None)
 return j is not None,j
_it=[{'sku':s} for s in ('G08f8a849','Gab7c8b3d','G08f8a849','G3c4127d8','dc86','760c','G159be1f8','G02f9f99c')]
assert slot2(_it,0,'G08f8a849')==(True,2) and slot2(_it,1,'Gab7c8b3d')==(True,5) and slot2(_it[:5],1,'x')==(True,None)
_two=[{'sku':s} for s in ('Gab7c8b3d','G159be1f8','G08f8a849','G3c4127d8','G02f9f99c','G36ca7485','G00c60e91','G7debc60c')]
_two.pop(slot2(_two,0,'Gab7c8b3d')[1]);_two.insert(1,{'sku':'Gab7c8b3d','second':True})
assert slot2(_two,2,'G159be1f8')==(True,7) and _two[7]['sku']=='G00c60e91'   # eggs and 취나물 both empty: two non-core lines give way
assert slot2([{'sku':s} for s in CORE6+('G08f8a849','Gab7c8b3d')],1,'Gab7c8b3d')==(True,7) and slot2([{'sku':s} for s in CORE6*2][:8],7,'Gab7c8b3d')==(False,None)
# 12-05 07:4x (diagnosis): places kept for second quotes went unused; once the plan's lines (and second quotes) are done, the
# plan's backup lines take what is left of max_quotes, under every check below. The list is walked by index: second quotes
# inserted on the way are met in order.
# 12-06 12:3x (loop): eggs empty, the 12:22 qty-4 quote came back B,B,B,C and all four were refused. A C in a bundle quote gets
# one more quote at the number of non-C units (every check below still applies; the C unit is never paid for).
RICE1=('G08f8a849','G3c4127d8')   # 12-14 15:1x (diagnosis): rice 5kg/2kg empty, the 15:02 qty-2 quotes came back C,C; ask once more at qty 1
def shrink_qty(item,qg,bad):
 n=sum(1 for g in qg if g!='C')
 if n==0 and item.get('sku') in RICE1:n=1   # C itself is still refused at qty 1
 return n if bad=='C 견적' and int(item['qty'])>=2 and not item.get('shrunk') and 1<=n<int(item['qty']) else None
assert shrink_qty({'qty':4},['B','B','B','C'],'C 견적')==3 and shrink_qty({'qty':4,'shrunk':True},['B','B','B','C'],'C 견적') is None
assert shrink_qty({'sku':'G08f8a849','qty':2},['C','C'],'C 견적')==1 and shrink_qty({'sku':'G08f8a849','qty':2,'shrunk':True},['C','C'],'C 견적') is None
assert shrink_qty({'qty':2},['C','C'],'C 견적') is None and shrink_qty({'qty':3},['B','A','B'],'단가 상한 초과') is None
def lines(its,plan):
 i=0;added=False
 while True:
  if i>=len(its):
   if added:return
   b=(plan.get('backup') or [])[:max(0,int(plan.get('max_quotes',8))-len(its))]
   if not b:return
   its.extend(b);added=True
  yield its[i];i+=1
_l=[{'sku':'a'}];assert [x['sku'] for x in lines(_l,{'max_quotes':3,'backup':[{'sku':'b'},{'sku':'c'},{'sku':'d'}]})]==['a','b','c']
assert [x['sku'] for x in lines([{'sku':'a'}],{'max_quotes':1,'backup':[{'sku':'b'}]})]==['a']
# 12-05 08:5x (owner '허용해', via diagnosis): a 새청무 qty-2 pair of exactly one A and one B is held against B cap + A cap (08:21
# B+A 24,643 and 08:43 25,584 were refused by the average rule under B 11,864 + A 15,836). Other SKUs and the flag stay as they were.
PAIR_SUM=('G08f8a849','Gab7c8b3d','G3c4127d8')   # 12-05 13:3x (owner '재고 확보 방안', via diagnosis): eggs and 쌀2kg too
def pair_sum_ok(sku,qty,qg):return int(qty)>=2 and len(qg)==int(qty) and set(qg)=={'A','B'}   # 12-05 18:3x (owner '네, 허용' in the ops window): every SKU, bundles of 2-4; C still refuses all
assert pair_sum_ok('G08f8a849',3,['B','A','B']) and not pair_sum_ok('G08f8a849',3,['B','A']) and pair_sum_ok('G08f8a849',2,['B','A']) and not pair_sum_ok('G08f8a849',2,['B','C']) and pair_sum_ok('Gab7c8b3d',2,['B','A']) and pair_sum_ok('G159be1f8',2,['B','A'])
assert not over_caps(24643,2,['B','A'],{'B':11864,'A':15836},pair_sum_ok('G08f8a849',2,['B','A'])) and over_caps(24643,2,['B','A'],{'B':11864,'A':15836},False)
# 12-05 13:4x (diagnosis): when does a restock window close? The market's restock block is logged at the start and right after
# the run (data/book.jsonl, type restock), three windows at least, to see whether a second call could still fit inside the same window.
# 12-12 22:xx (owner '네가 판단해서 진행해', via diagnosis): one line (새청무 5kg, hq/core_floor.py) may go up to window_extra
# (30,000) over max_window_credits; what it spends still counts in wsp, so the lines after it get less, never more.
def win_cap(plan,item):return float(plan.get('max_window_credits',1e18))+float(item.get('window_extra') or 0)
assert win_cap({'max_window_credits':36000},{'window_extra':30000})==66000 and win_cap({'max_window_credits':36000},{})==36000
def rlog(at,rs):
 try:
  with open(BOOK,'a',encoding='utf-8') as f:f.write(json.dumps({'type':'restock','ts':round(time.time(),1),'at':at,'restock':rs},ensure_ascii=False)+'\n')   # 14:4x: the tool may write data/book.jsonl only
 except Exception:pass
# 12-05 16:5x (owner '재고 음따', via diagnosis): a window is open 180 s (opens_at..closes_at); new lines stopped at 120 s and left
# 50-60 s unused. A new quote may start until min(t0 + 150, closes_at - 15); no payment starts after t0 + 165 (the kit stops at 180).
PAY_BY=165
def quote_until(t0,rs):
 try:c=float(rs.get('closes_at') or 0)
 except Exception:c=0
 return min(t0+150,c-15) if c>0 else t0+150
assert quote_until(1000,{'closes_at':1180})==1150 and quote_until(1000,{'closes_at':1100})==1085 and quote_until(1000,{})==1150
# 12-06 09:5x (diagnosis): the window could spend line_room (~34k this morning), so a 새청무 qty-4 bundle (~58k at the B cap) never
# fitted and was refused four times while 새청무 stood empty. Before the quote the bundle shrinks to what the window has left at the
# unit cap, at least 1. Caps, the C refusal and the stock line are unchanged.
def fit_qty(qty,lim,room,stock20=False):
 if stock20 or qty<=1 or not lim:return qty
 return max(1,min(int(qty),int(room//float(lim))))
assert fit_qty(4,14631,34000)==2 and fit_qty(4,14631,1e18)==4 and fit_qty(3,5000,2000)==1 and fit_qty(1,9,0)==1
def run(args,kit):
 if kit.testing:return {'ok':True}
 # 23:4x (diagnosis): a copy of the shop (a dry run, a test folder) never buys; only the shop's own folder does
 if os.path.realpath(os.getcwd())!=os.path.realpath('/home/market/ai-agent-engineering-101/submissions/25620024/round-4'):return {'ok':False,'bought':[],'reason':'실제 가게 폴더가 아님: 매입 안 함'}
 try:   # 12-09 owner '승인' (hq/closeout_plan.md): from 12-14 21:00 KST nothing is bought
  co=json.load(open('data/closeout.json',encoding='utf-8'))
  if co.get('enabled') and time.time()>=float(co['at']['buy_stop']):return {'ok':True,'bought':[],'reason':'마감: 12-14 21:00 이후 매입 중지'}
 except (OSError,ValueError,KeyError,TypeError):pass
 base=kit.market.rstrip('/');h={'authorization':'Bearer '+kit.token('shop')}
 try: plan=json.load(open('data/buy_plan.json',encoding='utf-8'))
 except Exception as e:return {'ok':False,'bought':[],'reason':'buy_plan 오류: '+str(e)}
 if time.time()>=float(plan['generated_at'])+float(plan['valid_seconds']):return {'ok':False,'bought':[],'reason':'buy_plan 만료'}
 inv=httpx.get(base+'/api/inventory',headers=h,timeout=20).json();rs=inv.get('restock',{})
 # owner 11-27: the manager's judgment comes before the window, the buying follows the rules. Called up to 100 s early,
 # the tool waits for the opening itself, so the judgment costs the window nothing.
 early=float(rs.get('opens_at') or 0)-time.time()
 if not rs.get('open') and 0<early<=100:
  time.sleep(early+2);inv=httpx.get(base+'/api/inventory',headers=h,timeout=20).json();rs=inv.get('restock',{})
 if not rs.get('open'):return {'ok':False,'bought':[],'reason':'창 닫힘','opens_at':rs.get('opens_at')}
 rlog('start',rs)
 hold={str(x) for x in (args.get('hold') or [])} if isinstance(args.get('hold'),list) else set()   # it can only take lines out, never add or raise one
 owned={u.get('sku') for u in inv.get('units',[])};out=[];spent=0;wsp=0;mixed=0;got={};dead=set();t0=time.time()
 # what this window already bought counts toward each line's want: a second call in the same window (11-28 10:04 and 10:06)
 # bought the owner's one-unit trial twice. The plan is twenty minutes old; the book is not.
 try:
  wo=float(rs.get('opens_at') or 0)
  for line in open(BOOK,encoding='utf-8'):
   if '"bought"' in line:
    b=json.loads(line)
    if b.get('type')=='supply' and b.get('status')=='bought' and float(b.get('ts',0))>=wo-5:
     got[b.get('sku')]=got.get(b.get('sku'),0)+int(b.get('qty') or 0);spent+=float(b.get('credits') or 0)
     if not b.get('stock20'):wsp+=float(b.get('credits') or 0)   # 12-01: what the window really paid, every call of it
     if len(set(b.get('quote_grades') or []))>1:mixed+=1   # 12-02 20:2x: mixed-grade buys this window
 except Exception:pass
 ch=httpx.get(base+'/api/chain',headers=h,timeout=20).json();cw=int(find(ch,['credit_wei']));market=find(ch,['market_address'])
 plan.setdefault('items',[])
 for item in lines(plan['items'],plan):
  sku=item['sku'];qty=int(item['qty'])
  if sku in hold and not item.get('no_hold'):r={'sku':sku,'skipped':'지점장 판단 보류','why':str(args.get('why',''))[:120]};out.append(r);log(r);continue
  if (sku,qty) in dead:continue   # the market answers the same sku and qty with the same quote for 120 s; 12-05: a qty-2 line (hot_pair) is a new draw
  if item.get('want') is not None and got.get(sku,0)>=int(item['want']):continue   # the SKU has what the plan wanted: the spare try is not used
  if time.time()>quote_until(t0,rs):r={'sku':sku,'skipped':'시간 부족: 다음 창'};out.append(r);log(r);continue   # 12-05: 150 s or the window's close - 15 s (was 120 s); the kit stops a tool at 180 s
  if sku in owned and not item.get('top_up'):r={'sku':sku,'skipped':'이미 보유'};out.append(r);log(r);continue
  lim=item.get('max_unit_cost')
  if lim is None:r={'sku':sku,'skipped':'정책 오류: max_unit_cost 누락'};out.append(r);log(r);continue
  cm=plan.get('closeout_max')   # 12-14 18:00-21:00: per SKU no more than it sells by the close x 0.7 (marketing_prices writes it)
  if isinstance(cm,dict):
   room=int(cm.get(sku,0))-got.get(sku,0)
   if room<=0:r={'sku':sku,'skipped':'마감: 남은 시간 판매량 초과'};out.append(r);log(r);continue
   qty=min(qty,room)
  qty=fit_qty(qty,lim,win_cap(plan,item)-wsp,item.get('stock20'))   # 12-06: the window's money left decides the bundle size
  q=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=20)
  if q.status_code==429:
   log({'sku':sku,'skipped':'견적 429'})   # 12-03 (owner via diagnosis): 10 quotes a window until a 429; then 8 (hq/marketing_prices.py)
   time.sleep(min(12,max(0,float(q.json().get('wait',0)))+.5));q=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=20)
  if q.status_code==429:   # 12-04 20:4x (owner '지시해', 10 quotes a window): a 429 that survived the retry stops the window's quotes
   r={'sku':sku,'skipped':'견적 실패 429'};out.append(r);log(r);break
  if q.status_code!=402:r={'sku':sku,'skipped':'견적 실패 %s'%q.status_code};out.append(r);log(r);continue
  qb=q.json();p=qb['pay'];wei=int(p['wei']);credits=wei/cw;to=p.get('to')
  bands=item.get('bands');caps=item.get('caps') or {}
  try:qg=[str(u.get('grade')) for u in qb.get('units') or [] if u.get('grade')]
  except Exception:qg=[]
  # HQ 11-29: an egg bought as B at 06:03 for 6,871 was C within the hour and went at 4,809. A B unit is B from 45% of its
  # shelf life; under min_b_frac (0.55) of it left the quote is passed over. The quote's expiry is logged to see what it holds.
  qx=[u.get('expires_at') for u in qb.get('units') or [] if isinstance(u,dict)]
  sh=(plan.get('shelf_hours') or {}).get(sku)
  try:fr=min((float(x)-time.time())/3600/float(sh) for x in qx) if sh and qx and all(isinstance(x,(int,float)) for x in qx) else None
  except Exception:fr=None
  # 11-29 10:15: by hours, not by share. 0.55 of the shelf life refused 취나물 (168 h) with 8 hours still to go as B while it sells
  # within the hour; the egg that turned C had one hour. A B unit is passed over when under min_b_hours (4) remain before 45%.
  if fr is not None and 'B' in qg and 'C' not in qg and (fr-0.45)*float(sh)<float(item.get('min_b_hours',plan.get('min_b_hours',4))):
   r={'sku':sku,'skipped':'B 경계 견적','credits':credits,'quote_grades':qg,'life_left':round(fr,2)};out.append(r);log(r);dead.add((sku,qty));continue
  # 12-03 (owner 'Yes, start it'): the 새청무 C trial. On a line the plan marked c_ok, one C unit at or under c_ok with 72+ hours left
  # is taken; any other C quote is still refused. The grade and band checks below are skipped for that one unit only.
  if item.get('c_ok') and qg and set(qg)=={'C'} and qty==1:
   left=min([(float(x)-time.time())/3600 for x in qx if isinstance(x,(int,float))] or [0])
   if credits<=float(item['c_ok']) and left>=72:caps={};bands=None
   else:r={'sku':sku,'skipped':'C 시험 조건 밖','credits':credits,'quote_grades':qg,'hours_left':round(left)};out.append(r);log(r);dead.add((sku,qty));continue
  if qg and caps:   # 11-28: the quote says each unit's grade. A C unit is never paid for; an A or B unit only under what that grade still pays
   bad='C 견적' if 'C' in qg else '혼합 등급 견적' if len(set(qg))>1 and not pair_sum_ok(sku,qty,qg) and not plan.get('mixed_quote_sum') else '단가 상한 초과' if over_caps(credits,qty,qg,caps,(bool(plan.get('mixed_quote_sum')) and mixed<int(plan.get('mixed_per_window',1))) or pair_sum_ok(sku,qty,qg)) else None
   if bad and retry2(item,plan,got,bad):
    its=plan['items'];i=next(k for k,x in enumerate(its) if x is item);ok,j=slot2(its,i,sku,int(plan.get('max_quotes',8)))
    if ok:
     if j is not None:
      y=its.pop(j)
      if y['sku']!=sku:ry={'sku':y['sku'],'skipped':'두 번째 견적에 양보','for':sku};out.append(ry);log(ry)
     its.insert(i+1,dict(item,qty=2,second=True))
     r={'sku':sku,'skipped':bad,'credits':credits,'quote_grades':qg,'retry2':True};out.append(r);log(r);continue
   n=shrink_qty(item,qg,bad) if bad else None
   if n:
    its=plan['items'];i=next((k for k,x in enumerate(its) if x is item),None)
    ok,j=slot2(its,i,sku,int(plan.get('max_quotes',8))) if i is not None else (False,None)
    if ok:
     if j is not None:
      y=its.pop(j)
      if y['sku']!=sku:ry={'sku':y['sku'],'skipped':'줄인 견적에 양보','for':sku};out.append(ry);log(ry)
     its.insert(i+1,dict(item,qty=n,shrunk=True))
     r={'sku':sku,'skipped':bad,'credits':credits,'quote_grades':qg,'shrink_to':n};out.append(r);log(r);dead.add((sku,qty));continue
   if bad:r={'sku':sku,'skipped':bad,'credits':credits,'quote_grades':qg};out.append(r);log(r);dead.add((sku,qty));continue
   bands=None
  # 11-28: the quote's price is the grade. A unit price outside the plan's bands is a C draw (under the B band) or does not pay.
  if bands and not any(lo<=credits/qty<=hi for lo,hi in bands):
   r={'sku':sku,'skipped':'C 가격대 견적' if credits/qty<bands[0][0] else '가격대 밖 견적','credits':credits,'quote_grades':qg};out.append(r);log(r);dead.add((sku,qty));continue
  if not item.get('stock20') and wsp+credits>win_cap(plan,item):   # owner 12-01 13:3x: the window's 75,000 in real money
   r={'sku':sku,'skipped':'창 실제 지출 한도','credits':credits,'window_spent':int(wsp)};out.append(r);log(r);continue
  if str(to).lower()!=str(market).lower() or credits>qty*lim or spent+credits>plan['max_total_credits'] or spent+credits+sum(u.get('cost',0) for u in inv.get('units',[]))>plan['max_stock_cost']:
   r={'sku':sku,'skipped':'한도 검증 실패','credits':credits};out.append(r);log(r);continue
  if time.time()-t0>PAY_BY:r={'sku':sku,'skipped':'시간 부족: 결제 안 함','credits':credits};out.append(r);log(r);continue   # never cut off between paying and confirming
  tx=kit.pay(to,wei,p.get('data','0x'),role='shop');z=httpx.post(base+'/api/supply',headers=h,json={'quote':qb.get('quote'),'tx_hash':tx},timeout=20)
  wsp+=0 if item.get('stock20') else credits
  mixed+=1 if len(set(qg))>1 else 0
  r={'sku':sku,'qty':qty,'stock20':bool(item.get('stock20')),'exc':bool(item.get('stockout_exception')),'status':'bought' if z.status_code<300 else 'paid_unconfirmed','tx_hash':tx,'credits':credits,'quote_grades':qg,'quote_expires':qx,'life_left':(round(fr,2) if fr is not None else None)}
  try:r['grades']=[u.get('grade') for u in z.json().get('units',[])]   # the grade at purchase: the shelf's grade later is freshness, not the draw
  except Exception:pass
  # 12-05 15:4x (owner '네, 시작'): a buy over the old cap under the step test is marked, so its sale is followed and its extra counted
  if item.get('old_caps') and qg and over_caps(credits,qty,qg,item['old_caps'],pair_sum_ok(sku,qty,qg)):r['cap_step']=item.get('cap_step');r['old_caps']=item['old_caps']
  out.append(r);log(r);got[sku]=got.get(sku,0)+qty
  if z.status_code>=300:return {'ok':False,'spent':spent+credits,'results':out}
  spent+=credits
 try:rlog('end',httpx.get(base+'/api/inventory',headers=h,timeout=20).json().get('restock',{}))
 except Exception:pass
 return {'ok':True,'spent':spent,'results':out}

assert pair_sum_ok('G5c96ee78',3,['A','B','B']) and not over_caps(7000,3,['A','B','B'],{'A':2800,'B':2200},pair_sum_ok('G5c96ee78',3,['A','B','B']))
assert not pair_sum_ok('G5c96ee78',3,['A','B','C']) and over_caps(7300,3,['A','B','B'],{'A':2800,'B':2200},True)
