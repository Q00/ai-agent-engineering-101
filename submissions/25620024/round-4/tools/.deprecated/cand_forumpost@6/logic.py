import json,re
LABEL='다담 된장·청국장·우렁강된장 찌개양념 3종 중 택1'
def change(text,d):
 lines=text.split('\n')
 if not lines or not re.search(r'다담',lines[0]) or not re.search(r'3종|택\s*1',lines[0]): return text
 blob=json.dumps(d,ensure_ascii=False)
 # 상품 사전에서 해당 상품에 연결된 용량만 인정한다.
 def entries(x):
  if isinstance(x,dict):
   if '다담' in json.dumps(x,ensure_ascii=False) and not any(isinstance(v,(dict,list)) for v in x.values()): yield x
   for v in x.values(): yield from entries(v)
  elif isinstance(x,list):
   for v in x: yield from entries(v)
 found=any(re.search(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l)\b',json.dumps(e,ensure_ascii=False),re.I) for e in entries(d))
 suffix='' if found else ' · 용량 미확인'
 lines[0]=re.sub(r'다담[^\n]*?(?:3종\s*(?:중\s*)?택\s*1|3종)',LABEL+suffix,lines[0],count=1)
 return '\n'.join(lines)
def run(args,kit):
 ns={};exec(compile(open('tools/forumpost/logic.py',encoding='utf-8').read(),'forumpost','exec'),ns)
 a=dict(args)
 if not a.get('thread'):
  try:
   with open('data/product_dict.json',encoding='utf-8') as f:d=json.load(f)
   a['text']=change(str(a.get('text','')),d)
  except Exception:pass
 return ns['run'](a,kit)
