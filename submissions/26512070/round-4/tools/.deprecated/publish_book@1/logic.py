import os,json,time

def build(src,now):
 out=[]
 for name,p in sorted(src.get('people',{}).items()):
  events=p.get('events',[])
  if not events: continue
  last=events[-1]; obs=last.get('observation',{}); home=obs.get('lives_in')
  out.append({'name':name,'home':home if isinstance(home,str) else None,'affinity':0,'mood':None,'last_seen':last.get('observed_at'),'facts':{'신원':'공개 표시 이름; 동명이인 가능','호감도':'상호작용 근거 없는 중립 초기값'},'likes':[],'needs':[],'chapters':[],'history':[],'patterns':[{'when':'공개 마을 관측 시','does':'시장 방문자로 표시됨; 반복 관측은 독립 방문이나 구매의 증거가 아님'}]})
 return {'updated':int(now),'villagers':out}

def run(args,kit):
 with open('data/village_patterns.json',encoding='utf-8') as f: src=json.load(f)
 book=build(src,time.time()); os.makedirs('app',exist_ok=True)
 with open('app/book.json.tmp','w',encoding='utf-8') as f: json.dump(book,f,ensure_ascii=False,separators=(',',':'))
 os.replace('app/book.json.tmp','app/book.json')
 return {'file':'app/book.json','villagers':len(book['villagers']),'note':'공개 관측만 사용; 개인 대화와 이름만 일치하는 정산은 제외'}