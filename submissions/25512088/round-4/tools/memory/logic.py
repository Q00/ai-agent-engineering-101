import json,time,os,re,hashlib

WORKING_LIMIT=8
WORKING_CHARS=1600
WORKING_TTL=86400
EPISODE_KINDS={'settlement','refund','failure','strategy_result','customer_preference'}

def words(value):
 return {x.lower() for x in re.findall(r'[가-힣A-Za-z0-9]{2,}',str(value))}

def load_json(path,default):
 try:
  with open(path,encoding='utf-8') as f:return json.load(f)
 except (OSError,ValueError):return default

def save_json(path,value):
 tmp=path+'.tmp'
 with open(tmp,'w',encoding='utf-8') as f:
  json.dump(value,f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(tmp,path)

def clean_event(event,now):
 if not isinstance(event,dict):return None
 kind=str(event.get('kind','interaction'))[:40]
 text=' '.join(str(event.get('text','')).split())[:600]
 if not text:return None
 out={'ts':float(event.get('ts',now)),'kind':kind,'text':text,'verified':event.get('verified') is True}
 for key in ('customer','sku','order','ledger_seq','outcome','source'):
  value=event.get(key)
  if isinstance(value,(str,int,float)) and str(value):out[key]=value
 return out

def compact_working(rows,now):
 clean=[];chars=0
 for row in reversed(rows if isinstance(rows,list) else []):
  if not isinstance(row,dict):continue
  try:age=float(now)-float(row.get('ts',0))
  except (TypeError,ValueError):continue
  if age<0 or age>WORKING_TTL:continue
  size=len(str(row.get('text','')))
  if clean and (len(clean)>=WORKING_LIMIT or chars+size>WORKING_CHARS):continue
  clean.append(row);chars+=size
 return list(reversed(clean))

def episode_id(event):
 body={k:event.get(k) for k in ('kind','customer','sku','order','ledger_seq','outcome','text')}
 return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:24]

def read_episodes(path):
 rows=[]
 try:
  with open(path,encoding='utf-8') as f:
   for line in f:
    try:row=json.loads(line)
    except ValueError:continue
    if isinstance(row,dict):rows.append(row)
 except OSError:pass
 return rows

def recall(rows,query,limit=5):
 query_words=words(query)
 ranked=[]
 for row in rows if isinstance(rows,list) else []:
  overlap=len(query_words & words(' '.join(str(row.get(k,'')) for k in ('text','customer','sku','outcome'))))
  if query_words and overlap==0:continue
  ranked.append((overlap,float(row.get('ts',0)),row))
 return [x[2] for x in sorted(ranked,key=lambda x:(-x[0],-x[1]))[:max(1,min(int(limit),8))]]

def run(args,kit):
 mode=args.get('mode','recall');now=float(args.get('now',time.time()))
 if kit.testing:
  if mode=='test_compact':return {'working':compact_working(args.get('rows',[]),now)}
  if mode=='test_recall':return {'episodes':recall(args.get('rows',[]),args.get('query',''),args.get('limit',5))}
  if mode=='test_promote':
   e=clean_event(args.get('event'),now)
   return {'promotable':bool(e and e['verified'] and e['kind'] in EPISODE_KINDS),'event':e}
 if mode=='record':
  event=clean_event(args.get('event'),now)
  if event is None:return {'ok':False,'reason':'invalid_event'}
  doc=load_json('memory-working.json',{'schema':1,'events':[]})
  rows=compact_working((doc.get('events') or [])+[event],now)
  save_json('memory-working.json',{'schema':1,'updated_at':now,'events':rows})
  promoted=False
  if event['verified'] and event['kind'] in EPISODE_KINDS:
   event=dict(event,episode_id=episode_id(event))
   old=read_episodes('memory-episodes.jsonl')
   if not any(x.get('episode_id')==event['episode_id'] for x in old):
    with open('memory-episodes.jsonl','a',encoding='utf-8') as f:f.write(json.dumps(event,ensure_ascii=False,separators=(',',':'))+'\n')
    promoted=True
  return {'ok':True,'working_count':len(rows),'episodic_promoted':promoted}
 if mode=='recall':
  working=compact_working(load_json('memory-working.json',{}).get('events',[]),now)
  episodes=recall(read_episodes('memory-episodes.jsonl'),args.get('query',''),args.get('limit',5))
  return {'working':working,'episodes':episodes,'trust':'episodes contain only events recorded with verified=true'}
 return {'ok':False,'reason':'invalid_mode'}

