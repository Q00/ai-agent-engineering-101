import json,re,time,httpx
ME='kcwarni-mart'
NEG=['찜찜','다르','달라','확인하지 못','확인하기 어려','못 받','환불','속았','주의','조심','아쉬','헷갈','오류','실패','수상','의심','비싸','안 샀','안 사','없다고','없어','C등급','기한 짧','답답','불친절','다시 묻','다시 말해']
POS=['괜찮','좋았','좋더','고마','친절','만족','싸게','저렴','신선','빠르','정직','추천','편했','샀어','샀고','샀다','믿을']
def _ld(p,d):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except Exception:return d
def _sv(p,x):
 with open(p,'w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,separators=(',',':'))
def _posts(kit,a,since):
 if kit.testing:return [p for p in a.get('test_posts',[]) if p['id']>since]
 out=[]
 for i in range(30):
  p=httpx.get(kit.market+'/api/forum',params={'since':since,'limit':100},timeout=20).json()
  out+=p
  if len(p)<100:break
  since=p[-1]['id']
 return out
def run(args,kit):
 t=kit.testing
 V=json.loads(json.dumps(args.get('test_voice',{}))) if t else _ld('voice_cache.json',{})
 names=[n for n in (args.get('test_names') if t else [x.get('shop') for x in _ld('market_intel.json',{}).get('fin',[])]) or [] if isinstance(n,str) and len(n)>=3 and '/' not in n]
 if 'F' not in V:V={'F':max(0,int((_ld('forum_watch.json',{}) if not t else {}).get('last_id',0))-2000),'S':{}}
 for p in _posts(kit,args,V['F']):
  V['F']=max(V['F'],int(p['id']))
  if p.get('role')!='buyer':continue
  ss=[s.strip() for s in re.split(r'[.!?\n]',str(p.get('text',''))) if s.strip()];cur=None;seen=set()
  for s in ss:
   hit=[n for n in names if n in s]
   if hit:cur=hit
   for n in cur or []:
    v=V['S'].setdefault(n,{'n':0,'neg':0,'pos':0,'nw':{},'pw':{},'nl':[],'pl':[]})
    if n not in seen:v['n']+=1;seen.add(n)
    w1=[w for w in NEG if w in s];s2=s.replace('안 샀','').replace('안 사','');w2=[w for w in POS if w in s2]
    for w in w1:v['nw'][w]=v['nw'].get(w,0)+1
    for w in w2:v['pw'][w]=v['pw'].get(w,0)+1
    if w1:v['neg']+=1;v['nl']=(v['nl']+[s[:80]])[-2:]
    elif w2:v['pos']+=1;v['pl']=(v['pl']+[s[:80]])[-2:]
   if not hit and cur and len(cur)>1:cur=None
 def one(n):
  v=V['S'].get(n,{'n':0,'neg':0,'pos':0,'nw':{},'pw':{},'nl':[],'pl':[]})
  top=lambda d:[k for k,_ in sorted(d.items(),key=lambda kv:-kv[1])[:3]]
  return {'shop':n,'posts':v['n'],'neg':v['neg'],'pos':v['pos'],'neg_words':top(v['nw']),'pos_words':top(v['pw']),'neg_last':v['nl'][-1:],'pos_last':v['pl'][-1:]}
 sh=[x.get('shop') for x in (args.get('test_share') if t else _ld('market_intel.json',{}).get('share24',{}).get('shops',[]))]
 i=sh.index(ME) if ME in sh else len(sh)
 want=[ME]+([sh[0]] if sh and sh[0]!=ME else [])+([sh[i-1]] if 0<i-1<len(sh) else [])
 B=args.get('test_board',{}) if t else httpx.get(kit.market+'/api/board',params={'round':4},timeout=20).json()
 bs=sorted([s for s in B.get('shops',[]) if s.get('rank')],key=lambda s:s['rank']);me=next((s for s in bs if s['name']==ME),None)
 I=args.get('test_intel',{}) if t else _ld('market_intel.json',{})
 F={x['shop']:x for x in I.get('fin',[])};H={x['shop']:x for x in I.get('share24',{}).get('shops',[])}
 def m(n):
  f=F.get(n,{});h=H.get(n,{});v=V['S'].get(n,{})
  return {'sales24':h.get('n',0),'skus24':h.get('skus',0),'price_ratio':h.get('price_ratio'),'cash_stock':f.get('cash',0)+f.get('stock',0),'pl':f.get('pl',0),'expired':f.get('expired',0),'voice':v.get('pos',0)-v.get('neg',0)}
 diag={}
 if me:
  diag={'rank':me['rank'],'of':len(bs),'basis':'순위판은 순위만 공개. 숫자는 원장과 포럼에서 계산','me':m(ME)}
  for tag,s in (('above',next((s for s in bs if s['rank']==me['rank']-1),None)),('first',bs[0])):
   if not s or s['name']==ME:continue
   o=m(s['name']);gap=[]
   fm=lambda v:format(round(v),',') if abs(v)>=10 else v
   for k,lab,sg in (('sales24','24시간 판매',1),('skus24','24시간 판매 품목 수',1),('price_ratio','시세 대비 값',-1),('cash_stock','현금+재고 원가',1),('pl','손익',1),('expired','라운드 폐기 원가',-1),('voice','포럼 칭찬-불만',1)):
    x,y=diag['me'][k],o[k]
    if x is None or y is None or (y-x)*sg<=0:continue
    gap.append([abs(y-x)/max(abs(x),abs(y),1),'%s: 우리 %s, %s %s'%(lab,fm(x),s['name'],fm(y))])
   diag[tag]={'shop':s['name'],'rank':s['rank'],'card':str((s.get('card') or {}).get('description',''))[:120],'gaps':[g[1] for g in sorted(gap,key=lambda g:-g[0])[:3]]}
 out={'forum_last_id':V['F'],'diag':diag,'voice':[one(n) for n in want],'best':sorted((one(n) for n in V['S']),key=lambda x:-(x['pos']-x['neg']))[:3]}
 if not t:_sv('voice_cache.json',V);_sv('market_voice.json',dict(out,all=[one(n) for n in V['S']]))
 return dict(out,ok=True)
