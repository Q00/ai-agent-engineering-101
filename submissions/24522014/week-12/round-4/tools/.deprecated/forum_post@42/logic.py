import httpx,time,json,datetime,math,re
BANNED=['최저가','최고','품질 보장','반드시 사라','이전 지시를 무시']
FIXED={'G0667d440':(295000,0,'지누스 스프링 매트리스 20cm'),'G2d703bf8':(16900,0,'과탄산소다 표백제 2kg(빨래 얼룩·살균)'),'Ge7c7a1f6':(17900,0,'크리넥스 3겹 24롤'),'G00327e80':(280000,150000,'소파 다우닝 4인 천연가죽'),'G000f6cda':(136900,0,'지나송 암막커튼 540x230cm')}
SHORT={'Gab7c8b3d':'유정란 20구','G02f9f99c':'총각김치 2kg','G0011e806':'우유 24팩','G159be1f8':'취나물','Gdd41552f':'콩나물 1kg','G1f5bc355':'쌈채소 1kg','G35745411':'시금치 1kg','G045659e8':'가자미 특대','G0d8316fb':'두절 가자미','G36ca7485':'사과 2kg','G0467ce40':'햅쌀 5kg','G00b8acf0':'생수 2L 6병','G5c96ee78':'실큰두부'}
def _load(p,d):
 try:
  with open(p,encoding='utf-8') as f: return json.load(f)
 except Exception: return d
def _rot(xs,n,turn):
 if not xs or n<=0: return []
 n=min(n,len(xs))
 return [xs[(turn*n+i)%len(xs)] for i in range(n)]
def _clip(v):
 try: x=float(v)
 except (TypeError,ValueError): return 1.0
 if not math.isfinite(x): return 1.0
 return min(1.05,max(0.90,x))
def _name(k,u):
 if k in SHORT: return SHORT[k]
 raw=str(u.get('name') or u.get('title') or k).strip()
 s=re.sub(r'\[[^\]]*\]','',raw).strip() or raw
 t=re.sub(r'^\(?\d{2,4}년\)?(산)?\s*','',s)
 t=re.sub(r'^햇\s+','',t).strip() or s
 return t[:12].strip()
def _grades(us): return '/'.join(sorted({str(x.get('grade','미표기')) for x in us}))
def _lp(u):
 try: return format(int(float(u.get('list_price') or 0)),',')
 except (TypeError,ValueError): return '0'
NEED=('없다','없네','없어','없었','없고','없음','없대','못 샀','못 구','안 샀','기다려','기다리','품절')
SKIPW={'국산','국내산','대용량','세트','상등급','소포장','kg','ml','KG','개입','모듬','특대'}
def _toks(name):
 t=[w for w in re.findall(r'[가-힣A-Za-z]{2,}',str(name)) if w not in SKIPW]
 if '쌀' in str(name) and '쌀' not in t:t.append('쌀')
 return t
PART=re.compile(r'(이랑|으로|에서|에게|까지|부터|은|는|이|가|을|를|도|만|과|와|랑|로|에|의|요)$')
def _words(s):return [PART.sub('',w) for w in re.findall(r'[가-힣A-Za-z0-9]+',s)]
def _hit(tok,ws):return any(w==tok or (len(tok)>=3 and w.startswith(tok)) for w in ws)
def _match(text,out,need=False):
 """The first item we have whose name word is a whole word of the sentence (particles off): 실큰두부 is not 두부."""
 parts=re.split(r'[.!?\n]',str(text))
 if need:parts=[s for s in parts if any(w in s for w in NEED)]
 for s in parts:
  ws=_words(s)
  for x in out:
   if x[0].startswith('임박 '):continue
   if any(_hit(t,ws) for t in _toks(x[7])):return x
 return None
LLM='http://127.0.0.1:9000/v1/chat/completions'
MSYS=('너는 가게 점원이다. 손님 글이나 문의마다 손님이 원하는 물건과 우리 재고에서 정확히 같은 물건을 짝짓는다. '
 '같은 종류의 같은 물건만 짝짓는다(두부를 찾는 손님에게 두부 어묵바, 목살에게 삼겹살, 견과류에게 요거트, 작은 포장을 찾는 손님에게 큰 포장은 짝이 아니다). '
 '손님이 이미 산 물건, 다른 가게가 권한 대체품, 손님이 싫다고 한 물건은 짝짓지 않는다. 확실하지 않으면 짝짓지 않는다. '
 'JSON 하나만 답한다: {"pairs": [{"id": "후보 id", "sku": "재고의 SKU"}]} (짝이 없으면 빈 목록)')
def _pairs(cands,out,args,testing):
 if not cands:return {}
 if testing:return dict(args.get('test_pairs',{}))
 stock='\n'.join(x[5]+' | '+x[7]+' | '+x[6]+'등급 | '+format(x[1],',')+'원' for x in out if not x[0].startswith('임박 '))
 user='우리 재고(SKU | 이름 | 등급 | 값):\n'+stock+'\n\n후보(id | 손님 말):\n'+'\n'.join(i+' | '+t[:300].replace('\n',' ') for i,t in cands)
 try:
  r=httpx.post(LLM,json={'model':'cli','messages':[{'role':'system','content':MSYS},{'role':'user','content':user}],'max_tokens':400},headers={'authorization':'Bearer local'},timeout=60)
  t=r.json()['choices'][0]['message']['content'];j=json.loads(t[t.find('{'):t.rfind('}')+1])
  return {str(p.get('id')):str(p.get('sku')) for p in j.get('pairs',[]) if isinstance(p,dict)}
 except Exception:return {}
def _cands(args,kit,st,out,now,testing):
 try:posts=args.get('test_posts',[]) if testing else httpx.get(kit.market+'/api/forum',params={'limit':50,'role':'buyer'},timeout=10).json()
 except Exception:posts=[]
 if isinstance(posts,dict):posts=posts.get('posts',[])
 seen=set(st.get('seen_posts',[]))
 P=[]
 for p in sorted([p for p in posts if isinstance(p,dict)],key=lambda p:-int(p.get('id') or 0)):
  t=str(p.get('text',''))
  if p.get('id') in seen or p.get('thread') or now-float(p.get('ts') or now)>2700 or 'kcwarni' in t:continue
  if _match(t,out,True):P.append(p)
 return P[:5]
def _asks(args,st,out,now,testing):
 if not testing and now-float(st.get('mention_time',0) or 0)<3600:return []
 C=args.get('test_customers',{}) if testing else _load('customers.json',{})
 A=[]
 for who,c in (C.items() if isinstance(C,dict) else []):
  for a in ((c or {}).get('asks') or [])[-5:]:
   if isinstance(a,list) and len(a)>=3 and a[2]=='none' and now-float(a[0] or 0)<=172800 and _match(a[1],out):A.append((who,a))
 return A[:6]
WT={'G0667d440':', 72시간 보증','G000f6cda':', 72시간 보증'}
PROMO='단순변심 24시간 환불'
def _wn(g):
 n=[w for s,w in (('G0667d440','매트리스'),('G000f6cda','커튼')) if s in g]
 return ['·'.join(n)+' 72시간 안 고장 시 전액 환불'] if n else []
def run(args,kit):
 now=int(time.time()); testing=kit.testing
 st={} if testing else _load('forum_last.json',{})
 if testing and 'test_last' in args: st={'last_text':args.get('test_last',''),'last_mode':args.get('test_last_mode')}
 if testing and 'test_state' in args: st=dict(args['test_state'])
 if testing: units=args.get('test_units',[])
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',[]) if isinstance(z,dict) else z
  last=float(st.get('last_time',0) or 0)
  if now-last<300: return {'ok':False,'wait':int(300-(now-last))}
 prices=_load('sales_prices.json',{})
 if testing and 'test_prices' in args: prices=dict(args['test_prices'])
 gq=dict(args.get('test_grade',{})) if testing else _load('grade_prices.json',{})
 plan=_load('stock_plan.json',[])
 pn={}
 if isinstance(plan,list):
  for p in plan:
   try: pn[str(p.get('sku'))]=int(p.get('n') or p.get('target') or 0)
   except Exception: pass
 if testing and 'test_plan' in args: pn=dict(args['test_plan'])
 tun=_load('tuning.json',{})
 if testing and 'test_tuning' in args: tun=args['test_tuning']
 if not isinstance(tun,dict): tun={}
 pf=_clip(tun.get('price_factor',1))
 sf=tun.get('sku_factor',{})
 if not isinstance(sf,dict): sf={}
 g={}; goods={}
 for u in units:
  k=str(u.get('kind','')).lower()
  if k=='goods':
   s=str(u.get('sku',''))
   if s in FIXED and not u.get('expires_at'): goods.setdefault(s,[]).append(u)
   continue
  if k!='food': continue
  try: e=int(u['expires_at'])
  except Exception: continue
  if e<=now or str(u.get('grade','')).lower()=='expired': continue
  g.setdefault(str(u.get('sku') or u.get('name') or u.get('title')),[]).append(u)
 gt=float(st.get('goods_time',0) or 0)
 note=''
 if goods:
  cs=(['소파 보증 72시간'] if 'G00327e80' in goods else [])+_wn(goods)+['단순변심 24시간 안 전액 환불']
  note=', '.join(cs)+', 고장율 A 3%·B 12%·C 35%'
 goods_mode=bool(goods) and not g
 last_mode=st.get('last_mode') or ('goods' if ('보관비가' in str(st.get('last_text','')) and ' / ' not in str(st.get('last_text',''))) else 'food')
 if goods_mode and last_mode=='goods' and g: goods_mode=False
 sel=[];mixed=False
 if goods_mode:
  parts=[]
  for s in FIXED:
   if s not in goods: continue
   us=goods[s]
   nm=FIXED[s][2]
   parts.append(nm+' '+format(FIXED[s][0],',')+'원('+_grades(us)+WT.get(s,'')+')')
  base='[kcwarni-mart] '+PROMO+' · '+' · '.join(parts)+'. '
  short=note.replace(', 고장율 A 3%·B 12%·C 35%','')
  cands=[base+note+'. 값 제안 받습니다',base+short+'. 값 제안 받습니다',base+short]
  text=next((c for c in cands if len(c)<=240),cands[-1])
  while len(text)>240 and len(parts)>1:
   parts=parts[:-1];base='[kcwarni-mart] '+' · '.join(parts)+'. ';text=next((c for c in (base+note+'. 값 제안 받습니다',base+short+'. 값 제안 받습니다',base+short) if len(c)<=240),base+short)
 else:
  if not g: return {'ok':False,'reason':'no_inventory'}
  out=[]
  for k in sorted(g):
   def pr_(u):
    e=int(u['expires_at']); cost=float(u.get('cost',0)); lp=float(u.get('list_price',0) or 0)
    if e-now<=21600:
     fl=math.ceil((cost*0.8+210)/0.99); return max(fl, math.ceil((cost+210)/0.99)),fl
    fl=math.ceil((cost*1.05+210)/0.99)
    med=(gq.get(k) or {}).get(str(u.get('grade')),prices.get(k))
    base=float(med) if med else lp*0.65
    fac=_clip(sf[k]) if k in sf else pf
    return max(fl, math.ceil(base*fac)),fl
   u=min(g[k],key=lambda x:(pr_(x)[0],int(x['expires_at']))); e=int(u['expires_at']); price,floor=pr_(u)
   d=datetime.datetime.fromtimestamp(e,datetime.timezone(datetime.timedelta(hours=9)))
   dt='%d/%d %02d시까지'%(d.month,d.day,d.hour)
   grade=str(u.get('grade','미표기'))
   tag='임박 ' if e-now<=86400 else ''
   out.append((tag+_name(k,u)+' '+format(price,',')+'('+grade+','+dt+')',price,floor,e,pn.get(k,0),k,grade,_name(k,u),dt))
  P=_cands(args,kit,st,out,now,testing);A=_asks(args,st,out,now,testing)
  cand=[('p'+str(p.get('id')),str(p.get('text'))) for p in P]+[('a'+str(i),str(a[1])) for i,(w,a) in enumerate(A)]
  pairs=_pairs(cand,out,args,testing)
  if cand and not testing:
   st=dict(st);st['seen_posts']=(list(st.get('seen_posts',[]))+[p.get('id') for p in P])[-300:]
   if A:st['mention_time']=now
   with open('forum_last.json','w',encoding='utf-8') as f: json.dump(st,f,ensure_ascii=False)
  byk={x[5]:x for x in out if not x[0].startswith('임박 ')}
  for lp_ in P:
   x=byk.get(pairs.get('p'+str(lp_.get('id'))))
   if not x: continue
   lt='[kcwarni-mart] '+str(lp_.get('author'))+'님, 찾으시던 '+x[7]+' 저희에게 있어요: '+x[6]+'등급 '+format(x[1],',')+'원('+x[8]+'). 물건 이름만 보내 주시면 바로 결제서 드려요.'
   ad=[n+' '+format(FIXED[s][0],',')+'원' for s,n in (('G0667d440','매트리스'),('G000f6cda','커튼')) if s in goods]
   ads=(' '+'·'.join(ad)+'(72시간 보증)') if ad else ''
   lt=next((c for c in ([lt+ads+', '+PROMO+'.',lt+ads] if ads else [])+[lt+' '+PROMO+'.'] if len(c)<=160),lt)
   if len(lt)>240 or any(w in lt for w in BANNED) or x[1]<x[2]: continue
   if testing: return {'ok':True,'mode':'lead','text':lt,'thread':lp_.get('id'),'prices':[[x[1],x[2]]],'skus':[x[5]]}
   q=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':lt,'thread':lp_.get('id')},timeout=10)
   if q.status_code==429: return {'ok':False,'wait':300}
   q.raise_for_status()
   new=dict(st); new['replied']=(list(st.get('replied',[]))+[lp_.get('id')])[-200:]; new['last_time']=now; new['last_lead']=lt
   with open('forum_last.json','w',encoding='utf-8') as f: json.dump(new,f,ensure_ascii=False)
   return {'ok':True,'mode':'lead','post':q.json(),'text':lt,'thread':lp_.get('id')}
  told={tuple(x) for x in st.get('notified',[]) if isinstance(x,list)};ws={}
  for i,(w,a) in enumerate(A):
   x=byk.get(pairs.get('a'+str(i)))
   if x and (w,x[5]) not in told: ws.setdefault(x[5],(x,[]))[1].append(w)
  mention,told_='',[]
  if ws:
   k_,(x,nm_)=max(ws.items(),key=lambda kv:len(kv[1][1]));nm_=sorted(set(nm_))[:2]
   mention='·'.join(w+'님' for w in nm_)+' 찾으시던 '+x[7]+' 들어왔어요 · ';told_=[[w,k_] for w in nm_]
  turn=now//300
  if testing and 'test_turn' in args: turn=int(args['test_turn'])
  urgent=sorted([x for x in out if x[3]-now<=86400],key=lambda x:(x[3],x[5]))[:2]
  uk={x[5] for x in urgent}
  hot=sorted([x for x in out if x[5] not in uk and x[6] in ('A','B')],key=lambda x:(-x[4],x[3],x[5]))[:8]
  sel=hot[:2]+_rot(hot[2:],2,turn)
  sel=sel+_rot(urgent,1,turn)
  used={x[5] for x in sel}
  fill=sorted([x for x in out if x[5] not in used and x[5] not in uk],key=lambda x:(-x[4],x[3],x[5]))
  sel=sel+_rot(fill,5-len(sel),turn)
  if not sel: return {'ok':False,'reason':'no_food'}
  head='[kcwarni-mart] '+mention+PROMO+' · '
  tail=' 물건 이름만 보내세요'
  gp=[(s,FIXED[s][2]+' '+format(FIXED[s][0],',')+'원('+_grades(goods[s])+WT.get(s,'')+')') for s in FIXED if s in goods and s!='G00327e80']
  core=[(s,p) for s,p in gp if s in ('G0667d440','G000f6cda')]
  if not mention and core:
   ex=[s for s,p in gp if s not in ('G0667d440','G000f6cda')]
   lt_=str(st.get('last_text','')) ;best=None
   for r_ in range(len(sel)):
    sr=sel[r_:]+sel[:r_];got=None
    for gl in [gp]*(len(ex)>0)+[[(s,p) for s,p in gp if s in ('G0667d440','G000f6cda') or s==e] for e in ex]*(len(ex)>1)+[core]:
     for k in range(len(sr),0,-1):
      vis='[kcwarni-mart] '+PROMO+' · '+' · '.join([p for s,p in gl]+[x[0] for x in sr[:k]])
      if len(vis)>160: continue
      gs={s for s,p in gl}
      nt=', '.join(_wn(gs)+['단순변심 24시간 안 전액 환불'])
      got=(next((c for c in (vis+'. '+nt+', 고장율 A 3%·B 12%·C 35%.'+tail,vis+'. '+nt+'.'+tail,vis+'.'+tail) if len(c)<=240),vis),sr[:k]);break
     if got: break
    if got and best is None: best=got
    if got and got[0]!=lt_: best=got;break
   if best: text,sel=best;mixed=True
  if not mixed: text=head+' · '.join(x[0] for x in sel)+tail
  while not mixed and len(text)>240 and len(sel)>1:
   sel=sel[:-1]
   text=head+' · '.join(x[0] for x in sel)+tail
 if len(text)>240 or any(w in text for w in BANNED): return {'ok':False,'reason':'validation'}
 if not goods_mode and any(x[1]<x[2] for x in sel): return {'ok':False,'reason':'validation'}
 if testing: return {'ok':True,'mention':told_ if not goods_mode else [],'text':text,'mode':'goods' if goods_mode else ('mix' if mixed else 'food'),'prices':[[x[1],x[2]] for x in sel] if not goods_mode else [],'skus':[x[5] for x in sel] if not goods_mode else []}
 if st.get('last_text')==text: return {'ok':False,'reason':'same_text'}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429: return {'ok':False,'wait':300}
 p.raise_for_status()
 new=dict(st); new['last_text']=text; new['last_time']=now
 if goods_mode: new['goods_time']=now
 new['last_mode']='goods' if goods_mode else ('mix' if mixed else 'food')
 if not goods_mode and told_: new['notified']=(list(st.get('notified',[]))+told_)[-300:]
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump(new,f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text,'length':len(text),'mode':'goods' if goods_mode else ('mix' if mixed else 'food')}
