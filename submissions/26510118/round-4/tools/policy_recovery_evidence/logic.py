import json,re
from pathlib import Path
P=Path('data/journal.jsonl')
MATCH=re.compile(r'restock_targets|display_skus|expected_price|stock_cost_cap|haggle_pct|forum_interval_minutes|보충표|목표표|조정값|정책 변경|보충 목표',re.I)
def pick(lines,before,offset):
 rows=[];bad=0
 for line in lines:
  if not line.strip():continue
  try:
   obj=json.loads(line)
   if not isinstance(obj,dict) or type(obj.get('at')) is not int:raise ValueError()
   if obj['at']<before and MATCH.search(json.dumps(obj,ensure_ascii=False)):
    rows.append({k:obj[k] for k in ('at','kind','text','facts') if k in obj})
  except (ValueError,UnicodeError):bad+=1
 rows.sort(key=lambda x:x['at'],reverse=True)
 page=rows[offset:offset+3];return dict(ok=True,records=page,total_matches=len(rows),bad_lines=bad,next_offset=offset+len(page) if offset+len(page)<len(rows) else None)
def run(args,kit):
 b=args.get('before');o=args.get('offset',0)
 if type(b) is not int or b<1 or type(o) is not int or o<0:return dict(ok=False,error='invalid_arguments')
 if kit.testing:return dict(ok=False,error='test_file_access_disabled')
 try:
  with P.open('rb') as f:
   if f.seek(0,2)>16*1024*1024:return dict(ok=False,error='file_too_large')
   f.seek(0);return pick(f,b,o)
 except OSError:return dict(ok=False,error='journal_unavailable')