import json,os,time,re,datetime
from collections import Counter
PATH='data/testset.jsonl'; TALK='logs/talk.jsonl'
WORDS=['전기밥솥','밥솥','세탁기','건조기','냉장고','냉동고','청소기','전자레인지','텔레비전','TV','매트리스','토퍼','침대','이불','소파','식탁','책상','테이블','수납장','서랍장','컴퓨터','노트북','모니터','에어컨','정수기','가습기','공기청정기','식기세척기']
REASONS=('by_agent','missed_buy','complaint','multi_item')
def words(text):
 s=str(text or '').casefold(); spans=[]; out=[]
 for w in sorted(WORDS,key=lambda x:-len(x)):
  for m in re.finditer(re.escape(w.casefold()),s):
   if any(m.start()<b and m.end()>a for a,b in spans):continue
   spans.append((m.start(),m.end())); z={'전기밥솥':'밥솥','텔레비전':'TV'}.get(w,w)
   if z not in out:out.append(z)
 return out
def reasons(row):
 text=str(row.get('text') or '');reply=str(row.get('reply') or '');why=[]
 if row.get('by')=='agent':why.append('by_agent')
 if any(x in text for x in ('사겠','살게','구매','결제서 보내')) and '결제서' not in reply:why.append('missed_buy')
 if any(x in text for x in ('환불','고장','불만','서명','결제 못')):why.append('complaint')
 asked=words(text);answered=set(words(reply))
 if len(asked)>=2 and sum(w in answered for w in asked)==1:why.append('multi_item')
 return why
def day(ts):return datetime.datetime.fromtimestamp(ts,datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()
def select(talk,existing,now,hours,cap=20):
 ids={x.get('id') for x in existing if isinstance(x,dict)};counts=Counter();chosen=[]
 for x in existing:
  if not isinstance(x,dict):continue
  try:
   d=day(x['at'])
   for w in x.get('why',[]):
    if w in REASONS:counts[(d,w)]+=1
  except (KeyError,TypeError,ValueError,OverflowError,OSError):continue
 for x in sorted(talk,key=lambda r:r.get('ts',0) if isinstance(r,dict) and type(r.get('ts')) in (int,float) else 0):
  if not isinstance(x,dict):continue
  ts=x.get('ts');name=x.get('from')
  if type(ts) not in (int,float) or not now-hours*3600<=ts<=now or not isinstance(name,str) or not name:continue
  ident='t-%s-%s'%(ts,name)
  if ident in ids:continue
  try:d=day(ts)
  except (ValueError,OverflowError,OSError):continue
  why=[w for w in reasons(x) if counts[(d,w)]<cap]
  if not why:continue
  row={'id':ident,'at':ts,'from':name,'text':str(x.get('text') or ''),'reply':str(x.get('reply') or ''),'by':x.get('by'),'why':why,'expected':None,'added_by':'testset'}
  chosen.append(row);ids.add(ident)
  for w in why:counts[(d,w)]+=1
 return chosen
def read(path):
 rows=[];bad=0
 try:
  with open(path,encoding='utf-8') as f:
   for line in f:
    try:
     v=json.loads(line)
     if isinstance(v,dict):rows.append(v)
     else:bad+=1
    except ValueError:bad+=1
 except FileNotFoundError:pass
 return rows,bad
def stats(rows):
 c=Counter();filled=0
 for x in rows:
  for w in set(x.get('why',[]) if isinstance(x.get('why'),list) else []):
   if w in REASONS:c[w]+=1
  if x.get('expected') is not None:filled+=1
 recent=sorted((x for x in rows if type(x.get('at')) in (int,float)),key=lambda x:x['at'],reverse=True)[:5]
 return {'total':len(rows),'why':{w:c[w] for w in REASONS},'expected_filled':filled,'recent':[{'id':x.get('id'),'at':x.get('at'),'why':x.get('why'),'expected_filled':x.get('expected') is not None} for x in recent]}
def run(args,kit):
 op=args.get('op');hours=args.get('hours',24)
 if op not in ('collect','stats') or type(hours) not in (int,float) or not 0<hours<=720:return {'ok':False,'error':'invalid_arguments'}
 try:
  existing,bad=read(PATH)
  if op=='stats':return {'ok':True,**stats(existing),'bad_lines':bad}
  talk,bad_talk=read(TALK);chosen=select(talk,existing,time.time(),hours)
  dry=bool(args.get('dry_run')) or kit.testing
  if not dry and chosen:
   os.makedirs('data',exist_ok=True)
   with open(PATH,'a',encoding='utf-8') as f:
    for x in chosen:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
  counts=Counter(w for x in chosen for w in x['why'])
  return {'ok':True,'dry_run':dry,'added':len(chosen),'why':{w:counts[w] for w in REASONS},'bad_talk_lines':bad_talk,'bad_existing_lines':bad}
 except (OSError,ValueError,TypeError) as e:return {'ok':False,'error':str(e)}
