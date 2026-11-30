import json,re
from pathlib import Path
def run(args,kit):
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; rows=[x for x in rows if float(x.get('ts',0))>=1795867200]; labels=json.loads(Path('test_o18_labels.json').read_text()); out=[]
 for i,r in enumerate(rows):
  t=r.get('text',''); codes=set(re.findall(r'G[0-9a-f]{8}',t));
  if len(codes)==1 and '결제서' in t and re.search('부탁|보내|발급',t) and not re.search('이하|이상|미만|초과|제외|말고|빼고|않|아니|마세요|조건|괜찮|시간|등급만',t): out.append({'index':i,'text':t,'label':labels.get(str(i))})
 return out