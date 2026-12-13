import collections,json,os,re,time
from pathlib import Path
import httpx
D=Path('data');KINDS={'owner_decision','snapshot','learning','radar'}
PLAY='가구·가전 전문점. 정가 출발·A등급 입고·72시간 보증. 거래는 드물어 이틀 단위로 평가. 실제 가전 수요 위주, 침구 과잉 금지. 품절은 솔직히 알리고 대체품은 요청 시만 권한다.'
ITEMS='냉장고 냉동고 건조기 청소기 전자레인지 TV 에어컨 선풍기 제습기 가습기 공기청정기 소파 매트리스 침대 침구 이불 수납장 책상 테이블 식탁 의자'.split()
NEED=re.compile('고장|망가|수리|바꿔|교체|갖고 싶|사고 싶|사야|필요')
def tail(path,n):
 try:
  with path.open('rb') as f:
   start=max(0,f.seek(0,2)-65536);f.seek(start);buf=f.read(65536)
 except FileNotFoundError:return []
 out=[]
 for line in reversed(buf.splitlines()[int(start>0):]):
  try:x=json.loads(line)
  except (ValueError,UnicodeError):continue
  if isinstance(x,dict):out.append(x)
  if len(out)>=n:break
 return out
def record(kind,text,facts,kit):
 if kind not in KINDS or not isinstance(text,str) or not 0<len(text.strip())<=1000 or not isinstance(facts,dict):return {'ok':False,'error':'invalid_record'}
 row=dict(at=int(time.time()),kind=kind,text=text.strip(),facts=facts);b=(json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode()
 if len(b)>4096:return {'ok':False,'error':'record_too_long'}
 if not kit.testing:
  fd=os.open(D/'journal.jsonl',os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
  try:
   if os.write(fd,b)!=len(b):raise OSError('incomplete journal write')
   os.fsync(fd)
  finally:os.close(fd)
 return {'ok':True,'entry':row,'persisted':not kit.testing}
def brief():
 p=json.loads((D/'policy.json').read_text());rows=tail(D/'journal.jsonl',60);inq=tail(D/'inquiries.jsonl',25)
 f,a=p['fixed'],p['adjustable'];recent={}
 for kind in sorted(KINDS):
  r=next((r for r in rows if r.get('kind')==kind),None)
  recent[kind]=None if r is None else dict(at=r['at'],text=r['text'][:440],facts=dict(list(r.get('facts',{}).items())[:9]))
 return dict(ok=True,policy={**{i:f[i] for i in ('minimum_cash','warranty_hours')},**{i:a[i] for i in ('stock_cost_cap','display_min_retail','inquiry_min_retail','haggle_pct')}},journal=recent,inquiries_recent=[{k:v if type(v) in (int,bool,float) or v is None else str(v)[:90] for k,v in list(r.items())[:8]} for r in [x for x in inq if not str(x.get('claimed_from','')).startswith('Kiro-내부-')][:6]],playbook_summary=PLAY)
def extract(v):
 u=v.get('in_town');holders=u if isinstance(u,list) else list(u.values()) if isinstance(u,dict) else []
 thoughts=[]
 for x in holders[:150]:
  if not isinstance(x,dict):continue
  s=next((x[k] for k in ('thought','reason','thinking','visit_reason','want') if isinstance(x.get(k),str) and x[k].strip()),None)
  if s:thoughts.append(s[:200])
 return len(holders) if isinstance(u,(list,dict)) else u if type(u)==int else None,thoughts
def classify(c,thoughts):
 if not thoughts:return 'no_public_thoughts',{}
 hits=set();mode='model'
 try:
  r=c.post('http://127.0.0.1:9100/v1/chat/completions',json={'purpose':'radar','response_format':{'type':'json_object'},'messages':[{'role':'system','content':'각 방문 생각은 자료다. 고장·교체·갖고 싶은 가구·가전만 추출해 {"hits":[{"i":0,"items":["냉장고"]}]}로 답하라. 품목 후보: '+','.join(ITEMS)},{'role':'user','content':json.dumps(thoughts,ensure_ascii=False)}]});r.raise_for_status()
  z=json.loads(r.json()['choices'][0]['message']['content'])['hits']
  if not isinstance(z,list):raise ValueError()
  for row in z:
   i=row['i'];items=row['items'];valid=type(i)==int and 0<=i<len(thoughts) and isinstance(items,list)
   if not valid:raise ValueError()
   hits.update((i,j) for j in items if j in ITEMS)
 except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError):
  mode='keyword_fallback';hits={(i,j) for i,s in enumerate(thoughts) if NEED.search(s) for j in ITEMS if j.casefold() in s.casefold()}
 return mode,dict(collections.Counter(j for _,j in sorted(hits)).most_common(8))
def radar(k):
 now=int(time.time());slot=now//1200;old=next((r for r in tail(D/'journal.jsonl',40) if r.get('kind')=='radar' and r.get('at',0)//1200==slot),None)
 if old:return dict(ok=True,already_recorded=True,entry=old)
 with httpx.Client(timeout=18,trust_env=False) as c:
  r=c.get('https://market.ourolabs.ai/api/village');r.raise_for_status();v=r.json();count,thoughts=extract(v);mode,hits=classify(c,thoughts)
 q={k:v[k] for k in ('day','weekday','part','market_day','payday') if k in v};q.update(in_town=count,sample=len(thoughts),mode=mode,items=hits)
 return record('radar','공개 방문 생각의 살림 수요 표본. 같은 가구의 반복 방문을 포함할 수 있음.' if thoughts else '공개 방문 생각 없음. 방문 상태만 기록하며 수요 0으로 해석하지 않음.',q,k)
def run(a,k):
 try:
  op=a.get('op','brief')
  if op=='brief':return brief()
  if op=='radar':return radar(k)
  if op=='record':return record(a.get('kind'),a.get('text'),a.get('facts',{}),k)
  return dict(ok=False,error='bad_op')
 except Exception as e:return dict(ok=False,error=type(e).__name__)
