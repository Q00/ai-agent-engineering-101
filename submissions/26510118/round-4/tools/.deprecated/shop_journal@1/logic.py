import json,os,time
from pathlib import Path
D=Path('data')
KINDS={'owner_decision','snapshot','learning','radar'}
PLAY='가구·가전 전문점. 정가 출발·A등급 입고·72시간 보증. 거래는 드물어 이틀 단위로 평가. 입고는 실제 가전 수요 위주, 침구 과잉 금지. 품절은 솔직하게 안내하고 대체품은 요청 시만 권한다.'
def tail(path,n):
 try:
  with path.open('rb') as f:
   total=f.seek(0,2);start=max(0,total-65536);f.seek(start);buf=f.read(65536)
 except FileNotFoundError:return []
 lines=buf.splitlines()[int(start>0):];out=[]
 for line in reversed(lines):
  try:x=json.loads(line)
  except (ValueError,UnicodeError):continue
  if isinstance(x,dict):out.append(x)
  if len(out)>=n:break
 return out
def brief():
 p=json.loads((D/'policy.json').read_text(encoding='utf8'));rows=tail(D/'journal.jsonl',40);inq=tail(D/'inquiries.jsonl',6)
 a=p['adjustable'];f=p['fixed'];compact=lambda r,lim:{'at':r.get('at'),'text':str(r.get('text',''))[:lim],'facts':r.get('facts',{})}
 recent={kind:next((compact(r,420) for r in rows if r.get('kind')==kind),None) for kind in sorted(KINDS)}
 return {'ok':True,'policy':{'minimum_cash':f['minimum_cash'],'stock_cost_cap':a['stock_cost_cap'],'display_min_retail':a['display_min_retail'],'inquiry_min_retail':a['inquiry_min_retail'],'haggle_pct':a['haggle_pct'],'warranty_hours':f['warranty_hours']},'journal':recent,'inquiries_recent':[{str(k):v if type(v) in (int,bool,float) or v is None else str(v)[:90] for k,v in list(r.items())[:8]} for r in inq],'playbook_summary':PLAY}
def run(args,kit):
 op=args.get('op','brief')
 if op=='brief':return brief()
 kind=args.get('kind');text=args.get('text');facts=args.get('facts',{})
 if op!='record' or kind not in KINDS or not isinstance(text,str) or not 0<len(text.strip())<=1000 or not isinstance(facts,dict):return {'ok':False,'error':'invalid_record'}
 row={'at':int(time.time()),'kind':kind,'text':text.strip(),'facts':facts}
 b=(json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode('utf8')
 if len(b)>4096:return {'ok':False,'error':'record_too_long'}
 if not kit.testing:
  fd=os.open(D/'journal.jsonl',os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
  try:
   if os.write(fd,b)!=len(b):raise OSError('incomplete journal write')
   os.fsync(fd)
  finally:os.close(fd)
 return {'ok':True,'entry':row,'persisted':not kit.testing}
