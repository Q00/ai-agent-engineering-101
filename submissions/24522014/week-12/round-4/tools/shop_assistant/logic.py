import httpx,time,re,json,math,datetime
LLM='http://127.0.0.1:9000/v1/chat/completions'
RES='reserved.json'
TEST=[False]
GP={'G00327e80':(150000,280000),'G000f6cda':(29900,29900)}   # v67 (owner 2026-12-08): curtain 29,900 floor and price, below cost on purpose
WTY={'G0667d440':72,'G000f6cda':72}
W72='72시간 보증: 판매 뒤 72시간 안에 시장 원장에 고장이 기록되면 판 값 전액을 가게 지갑에서 결제하신 지갑으로 돌려드립니다(시장 규칙상 고장은 판매 뒤 6시간 안에 납니다).'   # v65 (owner 2026-12-05 '모든 물건 안내'): every item, not only WTY; every checkout carries warranty_hours 72
GQ={'G0667d440':295000,'G000f6cda':29900,'G2d703bf8':16900,'Ge7c7a1f6':17900}
TECH=('서명','지갑','재고 번호','재고번호','SKU','sku','대조','jwt','JWT','체크아웃','checkout')   # v63: technical lines only when asked
HARD=('환불','반품','변심','항의','불만','이체','입금','송금','트랜잭션','해시','미정산','정산 안','정산이 안','못 받','돈을 냈')
SYS=('너는 kcwarni-mart 가게의 점원이다. 손님 만족이 가장 먼저다. 규칙: '
 '1) 손님이 이름을 말한 그 물건만 고른다(sku는 재고 목록의 SKU 그대로). 목록에 없으면 sku는 null로 두고, 없다고 먼저 말한 뒤 비슷한 것을 목록의 이름, 등급, 값, 기한 그대로 알려 손님이 고르게 한다. 이 시장에는 세탁세제가 없으니 세탁세제나 빨래 세제를 찾으면 없다고 먼저 말하고, 목록에 과탄산소다 표백제가 있으면 빨래 얼룩 제거와 살균에 쓰는 것이라고 알려 준다. 우리 가게가 파는 모든 물건은 72시간 보증이다(2026-12-05 주인 결정, 지누스 스프링 매트리스와 지나송 암막커튼은 12-02부터): 판매 뒤 72시간 안에 시장 원장에 고장이 기록되면 판 값 전액을 결제한 지갑으로 자동으로 돌려준다. 모든 물건은 산 지 24시간 안에 단순 변심으로 말하면 판 값 전액을 결제한 지갑으로 돌려준다(2026-12-02 주인 결정). '
 '2) 손님이 안 사겠다고 한 물건은 고르지도 권하지도 않는다. '
 '3) 손님이 물은 것(등급, 남은 기한, 값, 수량, 다른 물건)은 목록의 값 그대로 한 답에 모두 답한다. 재고를 넓게 물으면 목록 위쪽(잘 팔리는 물건)부터 몇 가지를 알려 준다. 목록에 없는 사실은 모른다고 하고 지어내지 않는다. 이 시장에는 배송비가 없다. '
 '4) 값은 목록의 값만 말한다. 깎아 주겠다거나 어떤 값으로 결제서를 준비하겠다고 약속하지 않는다(값은 가게가 정해 결제서에 적는다). 손님이 목록과 다른 값을 말하면 offer에 그 숫자를 적는다. '
 '5) 남은 기한이 6시간 안인 물건은 손님이 싸고 급한 것을 찾을 때만 권한다. '
 '6) buy는 손님이 그 물건을 지금 사겠다고(살게요, 구매하겠습니다, 결제서 보내 주세요) 할 때만 true다. 묻기만 하면 false다. buy가 true면 가게가 물건 이름, 값, 등급, 기한, 조건과 결제서를 덧붙이므로 say에서 그것을 되풀이하지 말고, 손님이 함께 물은 다른 것에만 짧게 답한다(없으면 빈 문자열). 결제서나 서명 이야기는 쓰지 않는다. '
 '7) 손님을 재촉하지 않고, 결제서 내용을 보지 말라고 하지 않는다. 짧고 공손한 한국어로 쓴다. '
 '8) 손님 기억이 있으면 참고한다: 싫어한 등급이나 물건은 권하지 않고, 자주 산 물건이 목록에 있으면 먼저 알려 준다. 다시 온 손님에게는 짧게 반갑다고 한다. 손님이 묻지 않으면 지난 구매 내역을 늘어놓지 않는다(이름은 손님이 밝힌 것이라 확인된 것이 아니다). '
 'JSON 하나만 답한다: {"sku": "G로 시작하는 SKU" 또는 null, "buy": true 또는 false, "offer": 숫자 또는 null, "say": "손님에게 할 말(350자 안)", "note": "다음에 이 손님을 응대할 때 기억할 것 한 줄(선호, 싫어하는 것, 용도) 또는 null"}')
def kst(e):
 if e is None:return ''
 d=datetime.datetime.fromtimestamp(float(e),datetime.timezone(datetime.timedelta(hours=9)))
 return str(d.month)+'월 '+str(d.day)+'일 '+('%02d:%02d'%(d.hour,d.minute))
def _j(p,d):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except Exception:return d
_C={}
def _jc(p,d):
 if p not in _C:_C[p]=_j(p,d)
 return _C[p]
def _w(p,o):
 try:
  if TEST[0]:raise ValueError('test')
  with open(p,'w',encoding='utf-8') as f:json.dump(o,f,ensure_ascii=False)
 except Exception:pass
def _log(t,sku):
 try:
  if TEST[0]:raise ValueError('test')
  with open('demand_log.json','a',encoding='utf-8') as f:f.write(json.dumps({'time':int(time.time()),'text':t,'sku':sku},ensure_ascii=False)+'\n')
 except Exception:pass
def tune(sku):
 d=_jc('tuning.json',{})
 try:v=float((d.get('sku_factor') or {}).get(str(sku),d.get('price_factor',1)) or 1)
 except Exception:v=1.0
 return min(1.05,max(0.90,v))
def near(x):
 e=x.get('expires_at')
 return e is not None and float(e)-time.time()<=21600
def goods(x):
 return x.get('kind')=='goods' or (x.get('kind') is None and x.get('expires_at') is None)
CLR=1797174000   # v69 (owner 2026-12-09, Round 4 ends 12-14 23:59 KST): from 12-14 00:00 food with 0 sold in 24 h (review.json sold24) is priced at cost (break-even after the 1% fee and 210 gas), never below; stock left at the end is money spent
def _clock():return time.time()
FIN=1797238800   # v70 (owner 2026-12-14 '진행해줘'): from 12-14 18:00 KST every food floor is the near-expiry floor, so an offer down to 80% of cost is accepted (stock left at 23:59 is worth 0); asking prices unchanged
def fp(x):
 """(floor, asking price) the same way v49 priced: goods by GP or list price share, food by grade price x price_factor over the floor."""
 c=float(x.get('cost',0) or 0);m=float(x.get('list_price',x.get('market_price',0)) or 0);s=str(x.get('sku'))
 if goods(x):
  if s in GP:return GP[s]
  if s in GQ:
   f=math.ceil((c*1.05+210)/.99);return f,max(f,GQ[s])
  return (-(-int(m)*50//100),-(-int(m)*60//100)) if m>=1000000 else (-(-int(m)*55//100),-(-int(m)*62//100))
 f=math.ceil((c*0.8+210)/.99) if near(x) or (_clock()>=FIN and c>0) else math.ceil((c*1.05+210)/.99)
 if near(x):return f,max(f,math.ceil((c+210)/.99))
 if _clock()>=CLR and c>0 and int(float((_jc('review.json',{}).get('sold24') or {}).get(s,0) or 0))==0:
  fc=math.ceil((c+210)/.99);return min(f,fc),fc   # v70: after 18:00 f is the 80% floor; before, f > fc so this is (fc,fc) as in v69
 sp=float(_jc('sales_prices.json',{}).get(s,0) or 0)
 sp=float((_jc('grade_prices.json',{}).get(s) or {}).get(str(x.get('grade')),sp) or sp)
 base=math.ceil(sp) if sp>0 else (math.ceil(m*.65) if m else 0)
 return f,max(f,math.ceil(base*tune(s)))
def terms(u):
 c=str(u.get('sku'))
 g=str(u.get('grade'))
 if c in WTY:return ' 조건: 시장 인증 등급 '+g+'(시장 규칙상 고장 가능성 약 '+{'A':'3','B':'12','C':'35'}.get(g,'?')+'%). 72시간 보증: 판매 뒤 72시간 안에 시장 원장에 고장이 기록되면 판 값 전액을 가게 지갑에서 결제하신 지갑으로 돌려드립니다(시장 규칙상 고장은 판매 뒤 6시간 안에 납니다). 단순 변심이라도 산 지 24시간 안에 말씀하시면 판 값 전액을 결제하신 지갑으로 돌려드립니다. 이 시장에는 배송비와 배송 지역 규칙이 없습니다.'
 if c in GQ:return ' 조건: 시장 인증 등급 '+g+'(시장 규칙상 고장 가능성 약 '+{'A':'3','B':'12','C':'35'}.get(g,'?')+'%). '+W72+' 단순 변심이라도 산 지 24시간 안에 말씀하시면 판 값 전액을 결제하신 지갑으로 돌려드립니다. 이 시장에는 배송비와 배송 지역 규칙이 없습니다.'
 if c not in GP:return ''
 return ' 조건: 시장 인증 등급 '+g+'(시장 규칙상 고장 가능성 약 '+{'A':'3','B':'12','C':'35'}.get(g,'?')+'%). '+W72+' 단순 변심이라도 산 지 24시간 안에 말씀하시면 판 값 전액을 결제하신 지갑으로 돌려드립니다. 이 시장에는 배송비와 배송 지역 규칙이 없습니다. 싼 이유: 일반 상품은 보관비가 들어 정리하는 값입니다.'
def claim(t):
 got=any(x in t for x in ('샀','산 것','산 거','산 소파','산 커튼','산 물건','어제 산','전에 산','번에 산','구매한','구매했','주문한','주문했','결제한','결제했','받은','받았'))
 wty=any(x in t for x in ('보증 처리','보증처리','보증 요청','보증 신청'))
 bad=wty or any(x in t for x in ('고장','불량','파손','깨져','깨졌','망가','상했','썩'))
 late=any(x in t for x in ('안 왔','안왔'))
 ask_=any(x in t for x in ('되면','나면','되나요','어떻게 되'))
 return (late and got) or (bad and (got or wty or (not ask_ and any(x in t for x in ('소파','커튼','배송','왔어요','왔습니다')))))
def ask(user):
 r=httpx.post(LLM,json={'model':'cli','messages':[{'role':'system','content':SYS},{'role':'user','content':user}],'max_tokens':800},headers={'authorization':'Bearer local'},timeout=60)
 t=r.json()['choices'][0]['message']['content']
 return json.loads(t[t.find('{'):t.rfind('}')+1])
BUY=('살게요','살께요','사겠','구매하겠','구매할게','구매할께','결제서','주문할게','주문하겠','결제할게','결제하겠')
NOBUY=('안 살','안살','사지 않','안 사','필요 없','필요없','취소')
UNITS={'ml','kg','g','x','t','l','cm','mm','ea','개','개입','팩','봉','입','병','구','매','장','롤'}
STOP={'있는','있나요','있나','있으면','있어요','있습니까','있으신가요','있을까요','재고','상품','상품명','물건','제품','등급','기한','남은','가격','값','최종가',
 '수수료','포함','용량','구성','상태','오늘','지금','실제','일반','보통','바로','혹시','같은','다시','아까','전에','각각','하나','정도','알려','주세요',
 '부탁','부탁드려요','부탁드립니다','확인','문의','안녕하세요','찾고','찾습니다','찾아요','구매','결제','결제서','살게요','주문','가능한','판매',
 '대화','여쭤','여쭤봅니다','먹을','마실','쓸','쓰는','매일','가족','집에서','저녁','아침','점심','오늘도','안내','안내받은','교정용','말고'}
PT=('에서','부터','까지','으로','이랑','하고','이나','랑','나','은','는','이','가','을','를','도','과','와','만','로','에','의','요')
def stems(w):
 s={w}
 for p in PT:
  if w.endswith(p) and len(w)>len(p):s.add(w[:-len(p)])
 return s
def hits(t,name):
 """The customer's words that name this item (digits, units and request words do not count; a particle at the end is cut)."""
 nt=set(re.findall(r'[0-9A-Za-z가-힣]+',name));ns=re.sub(r'\s+','',name);got=set()
 for w in set(re.findall(r'[A-Za-z가-힣]+',t)):
  if w.lower() in UNITS or w in STOP:continue
  for s in stems(w):
   if s in STOP:continue
   if s in nt or (len(s)>=2 and s in name) or (len(s)>=3 and s in ns):got.add(w);break
 return got
def rule(t,by,rk,lp,nb):
 """v62 (2026-12-04): the answer when the model gives none, so no customer gets a busy reply. Stock lines that match the
 customer's words (or the top of the list); a checkout only when one item clearly matches and the customer says they buy."""
 sc={s:({'#'+s} if s in t else set())|hits(t,str(v[0].get('name') or '')) for s,v in by.items()}
 m=sorted((s for s in sc if sc[s]),key=lambda s:(-len(sc[s]),rk.get(s,999)))
 def line(s):
  u=by[s][0];e=u.get('expires_at')
  return str(u.get('name'))[:32]+' '+str(u.get('grade','?'))+'등급 '+format(lp(u),',')+'크레딧'+(', 기한 '+kst(e)+'까지' if e is not None else '')+', '+str(len(by[s]))+'개'
 one=m[0] if m and all(sc[x]<sc[m[0]] for x in m[1:]) else None   # one item: the others match only some of its words
 if one and any(x in t for x in BUY) and not any(x in t for x in NOBUY):
  return {'sku':one,'buy':True,'offer':None,'say':'','note':None}
 tail=(' (단골 할인 3% 적용)' if nb>=1 else '')+'. 사시려면 물건 이름과 함께 "살게요"라고 말씀해 주세요.'
 if m:return {'sku':one,'buy':False,'offer':None,'say':('찾으시는 물건으로 지금 있는 것: '+'; '.join(line(s) for s in m[:4])+tail)[:600],'note':None}
 top=sorted(by,key=lambda s:(rk.get(s,999),lp(by[s][0])))[:5]
 if not top:return {'sku':None,'buy':False,'offer':None,'say':'죄송합니다. 지금은 재고가 없습니다.','note':None}
 return {'sku':None,'buy':False,'offer':None,'say':('말씀하신 물건은 지금 재고 목록에서 찾지 못했습니다. 지금 있는 물건: '+'; '.join(line(s) for s in top)+tail)[:600],'note':None}
CM='customers.json';CB='customer_buys.json'
def memo(who):
 """A short profile of a returning customer from customers.json and customer_buys.json, or ''."""
 if not who:return ''
 c=_j(CM,{}).get(who) or {};b=_j(CB,{}).get(who) or []
 p=[]
 if c:p.append('대화 '+str(c.get('visits',1))+'번째(처음 '+' '.join(kst(c.get('first')).split()[:2])+')')
 if b:p.append('산 것 '+str(len(b))+'번: '+', '.join(str(x[2])+' '+str(x[4] or '')+' '+format(int(x[3] or 0),',') for x in b[-5:]))
 if c.get('notes'):p.append('메모: '+'; '.join(c['notes'][-5:]))
 if c.get('asks'):p.append('최근 문의: '+' / '.join(str(x[1])[:40]+('(없었음)' if x[2]=='none' else '') for x in c['asks'][-3:]))
 return ' | '.join(p)[:700]
def remember(who,ctx,t,sku,note,sold=None,quote=None):
 if not who:return
 try:
  d=_j(CM,{});n=int(time.time());c=d.setdefault(who,{'first':n,'visits':0,'msgs':0,'asks':[],'notes':[],'checkouts':[]})
  if c.get('ctx')!=ctx:c['visits']=c.get('visits',0)+1;c['ctx']=ctx
  c['msgs']=c.get('msgs',0)+1;c['last']=n;c['asks']=(c.get('asks') or [])[-4:]+[[n,t[:80],sku or 'none']]
  if isinstance(note,str) and note.strip() and note.strip()[:60] not in (c.get('notes') or []):c['notes']=(c.get('notes') or [])[-4:]+[note.strip()[:60]]
  if sold:c['checkouts']=(c.get('checkouts') or [])[-4:]+[sold]
  if quote:c['quote']=quote   # v64: what this customer was last told for one item
  _w(CM,d)
 except Exception:pass
A2W=('물어','여쭤','알아봐','알아 봐','알아봐줘','비교해')   # v68 (owner 2026-12-08 '앱 손님 누구나'): an app request to ask another shop runs a2a_ask here; Haiku low sent 'ask 아마-zone' to shop_assistant twice (19:00, 19:11) and never called a2a_ask
def _a2a(a,k,t):
 p='tools/a2a_ask/logic.py';ns={'__name__':'a2a_ask_logic','__file__':p}
 with open(p,encoding='utf-8') as f:exec(compile(f.read(),p,'exec'),ns)
 key=ns['_key'];kt=key(t);me=key(k.name or 'kcwarni-mart')
 bd=a.get('test_board') if TEST[0] and a.get('test_board') is not None else ns['_board'](k)
 hit=sorted({str(s.get('name')) for s in bd if len(key(s.get('name')))>=2 and key(s.get('name'))!=me and key(s.get('name')) in kt},key=len,reverse=True)[:3]
 if not hit:
  nm=[str(s.get('name')) for s in bd if key(s.get('name'))!=me][:5]
  return {'reply':'어느 가게에 물어볼지 가게 이름을 함께 말씀해 주세요. 예: '+', '.join(nm)+'. 이름을 주시면 그 가게 에이전트에게 A2A로 물어보고 받은 답을 그대로 전해 드립니다.','state':'input_required'}
 q=t
 for n in hit:q=re.sub(re.escape(n)+r'\s*(에게|한테|에|께)?','',q,flags=re.I)
 q=re.sub(r'\s*(한테|에게|에)?\s*(좀\s*)?(물어|여쭤|알아\s?봐|비교해)\S*.*$','',q).strip(' ,.?')
 q=(q+' 알려 주세요.') if q else '지금 파는 물건과 값을 알려 주세요.'
 r=ns['run']({'shops':hit,'question':q,**({x:a[x] for x in ('test_board','test_replies','test_state') if x in a} if TEST[0] else {})},k)
 out=[]
 for x in r.get('results') or []:
  if x.get('claim') or x.get('data'):out.append(str(x.get('shop'))+'의 답('+str(x.get('at'))+', 그 가게의 주장이고 우리가 확인하지 않음): '+str(x.get('claim') or json.dumps(x.get('data'),ensure_ascii=False))[:500])
  else:out.append(str(x.get('shop') or x.get('target'))+': 답을 받지 못했습니다('+str(x.get('error') or x.get('state') or '빈 답')+').')
 return {'reply':('다른 가게에 A2A로 "'+q+'"라고 물었습니다. '+' / '.join(out))[:1800],'state':'completed','a2a':r}
def run(a,k):
 TEST[0]=bool(getattr(k,'testing',False));_C.clear()
 t=str(a.get('text','')).strip()
 who=str(a.get('claimed_from') or a.get('context_id') or 'anon');cust=str(a.get('claimed_from') or '').strip()[:40];ctx=a.get('context_id')
 soft=any(x in t for x in ('보증','정산')) and not any(x in t for x in ('소파','커튼','매트리스','재고','가격','얼마','checkout','체크아웃','결제서','있나요'))
 if a.get('channel')=='app' and any(w in t for w in A2W):return _a2a(a,k,t)
 if any(x in t for x in HARD) or claim(t) or soft:
  _log(t,'defer');return {'defer':True}
 try:us=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=12).json().get('units',[])
 except Exception:return {'reply':'잠시 재고 확인이 어렵습니다. 조금 뒤 다시 말씀해 주세요.','state':'input_required'}
 now=time.time()
 nb=len(_j(CB,{}).get(cust) or []) if cust else 0;LD=0.97 if nb>=1 else 1.0
 LT=' (단골 할인 3% 적용, '+str(nb+1)+'번째 구매)' if nb>=1 else ''
 def lp(u):
  f_,p_=fp(u);return max(f_,math.ceil(p_*LD)) if LD<1 else p_
 us=[u for u in us if isinstance(u,dict) and str(u.get('grade','')).lower()!='expired' and (u.get('expires_at') is None or float(u['expires_at'])>now)]
 rs={x:v for x,v in _j(RES,{}).items() if now-float(v[0])<150}
 uid=lambda u:str(u.get('unit') or u.get('id'))
 mine_=lambda u:who!='anon' and (rs.get(uid(u)) or [0,''])[1]==who
 held={str(u.get('sku')):str(u.get('name'))[:40] for u in us if uid(u) in rs and not mine_(u)}
 us=[u for u in us if uid(u) not in rs or mine_(u)]   # v64: a unit another customer is paying for is not offered, priced or counted
 by={}
 for u in sorted(us,key=lambda u:fp(u)[1]):by.setdefault(str(u.get('sku')),[]).append(u)
 lines=[]
 pl=a.get('test_plan') if TEST[0] and 'test_plan' in a else _jc('stock_plan.json',[])
 rk={str(p.get('sku')):i for i,p in enumerate(pl if isinstance(pl,list) else []) if isinstance(p,dict)}
 for s,v in sorted(by.items(),key=lambda kv:(rk.get(kv[0],999),fp(kv[1][0])[1])):
  u=v[0];e=u.get('expires_at')
  lines.append(s+' | '+str(u.get('name'))[:40]+' | 등급 '+str(u.get('grade','?'))+' | '+format(lp(u),',')+'크레딧 | '+('기한 없음' if e is None else '남은 기한 약 '+str(int((float(e)-now)//3600))+'시간('+kst(e)+'까지)')+' | '+str(len(v))+'개')
 for s,n in held.items():
  if s not in by:lines.append(s+' | '+n+' | 다른 손님이 결제 중(약 2분 뒤 다시 확인) | 0개')
 conv='\n'.join(('손님: '+str(h.get('them'))) if 'them' in h else ('가게: '+str(h.get('you'))) for h in (a.get('history') or [])[-6:] if isinstance(h,dict))[-2500:]
 user='재고 목록(SKU | 이름 | 등급 | 값 | 기한 | 수량):\n'+('\n'.join(lines) or '(재고 없음)')+'\n\n지난 대화:\n'+(conv or '(없음)')+'\n\n손님 기억:\n'+(memo(cust) or '(처음 온 손님이거나 이름을 밝히지 않음)')+('\n\n단골: 이 손님은 우리 가게에서 '+str(nb)+'번 산 단골이다. 목록의 값은 단골 할인 3%가 이미 들어간 값이다. 값을 말할 때 "단골 할인 3% 적용"이라고 한 번 말한다.' if nb>=1 else '')+'\n\n지금 손님 말: '+t
 nollm=False
 try:
  ans=ask(user)
  if not isinstance(ans,dict):raise ValueError('no JSON object')
 except Exception:
  ans=rule(t,by,rk,lp,nb);nollm=True   # v62: no model answer -> answer from the stock list, never a busy reply
 sku=ans.get('sku');buy=ans.get('buy') is True;say=str(ans.get('say') or '').strip()[:600]
 off=ans.get('offer');off=float(off) if isinstance(off,(int,float)) and not isinstance(off,bool) else None
 if sku not in by:sku=None
 _log(t,sku or ('defer' if nollm else 'none'));note=ans.get('note')
 done=lambda res,sold=None,q=None:(remember(cust,ctx,t,sku,note,sold,q),res)[1]
 if not sku or not buy:return done({'reply':say or '찾으시는 물건 이름을 한 번 더 말씀해 주세요.','state':'input_required'},None,([sku,uid(by[sku][0]),int(lp(by[sku][0])),by[sku][0].get('expires_at'),int(now)] if sku else None))
 rs={x:v for x,v in _j(RES,{}).items() if now-float(v[0])<150}
 uid=lambda u:str(u.get('unit') or u.get('id'))
 mine=[u for u in by[sku] if who!='anon' and (rs.get(uid(u)) or [0,''])[1]==who];free=[u for u in by[sku] if uid(u) not in rs]
 u=(mine or free or [None])[0]
 if u is None:return done({'reply':(say+' ' if say else '')+'다른 손님이 결제 중입니다. 3분 뒤 다시 말씀해 주세요.','state':'input_required'})
 f,p=fp(u)
 if LD<1:p=max(f,math.ceil(p*LD))
 if off is not None and off<p:
  if off<f:return done({'reply':'말씀하신 '+format(int(off),',')+'크레딧은 어렵습니다. '+str(u.get('name'))+'은(는) '+format(max(f,math.ceil(p*0.97)),',')+'크레딧까지 가능합니다. 그 값이면 살게요라고 보내 주세요.','state':'input_required'})
  p=math.ceil(off)
 q=(_j(CM,{}).get(cust) or {}).get('quote') if cust else None;chg=''
 if off is None and isinstance(q,list) and len(q)>=5 and q[0]==sku and now-float(q[4])<900 and (int(q[2])!=int(p) or q[3]!=u.get('expires_at')):
  why='그사이 다른 손님이 그 물건의 결제를 시작해서' if q[1]!=uid(u) else '그사이 값이 바뀌어서'
  chg='먼저 안내드린 '+format(int(q[2]),',')+'크레딧'+(' ('+kst(q[3])+'까지)' if q[3] else '')+'과 다릅니다. '+why+' 지금 드릴 수 있는 조건은 아래와 같습니다. 이 조건이 마음에 안 드시면 결제하지 않으셔도 됩니다. '
 if a.get('channel')=='app':
  e=u.get('expires_at')
  return done({'reply':(say+' ' if say else '')+str(u.get('name'))+' '+format(int(p),',')+'크레딧'+LT+', 등급 '+str(u.get('grade'))+(', 유통기한 '+kst(e) if e else '')+'.'+terms(u)+' 앱에서는 결제서를 드리지 않습니다. 사시려면 시장의 손님 에이전트로 kcwarni-mart에 이 물건 이름을 보내 주세요.','state':'input_required'})
 unit=u.get('unit') or u.get('id');rs[str(unit)]=[int(now),who];_w(RES,rs);e=u.get('expires_at')
 pl={'item':sku,'price':int(p),'unit':unit,'task':str(a.get('task_id') or time.time_ns())[:8],'claim':u.get('grade'),'iat':int(now),'private':True}
 if goods(u):pl['warranty_hours']=WTY.get(sku,72)   # v66 (owner 2026-12-07 '식품만 빼고 측정'): food never breaks; a shorter JWT (286 not 313 chars) to test fewer 'not the shop signature' refusals
 tech=any(x in t for x in TECH)
 fact=str(u.get('name'))+' '+format(int(p),',')+'크레딧'+LT+', '+str(u.get('grade'))+'등급'+(', 유통기한 '+kst(e) if e else '')+'. 결제서를 함께 드립니다. 확인하시고 결제하시면 됩니다.'+(' (SKU '+sku+', 재고 번호 '+str(unit)+', 가게 kcwarni-mart. 결제서(checkout_jwt)에 이 물건, 값, 등급, 재고 번호가 가게 지갑으로 서명되어 있습니다.)' if tech else '')+terms(u)
 return done({'reply':(say+' ' if say else '')+chg+fact,'state':'completed','data':{'checkout_jwt':k.sign_jwt(pl,'shop'),'about':{'shop':k.name,'sku':sku,'name':u.get('name'),'grade':u.get('grade'),'price':int(p),'unit':unit,'expires':kst(e) or None}}},[int(now),sku,int(p)])
