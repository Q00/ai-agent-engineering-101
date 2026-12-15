from runner import INPUTS,C,D
import json,time
def read(p):return [json.loads(l) for l in open(p)]
st=1797078455
windows=sorted({r['opens_at'] for r in read(D/'look_windows.jsonl') if r.get('opened') and r.get('opens_at',0)>st})
steps=[r for r in read(INPUTS['react']) if r.get('ts',0)>st]
supply=json.load(open(C/'memory.json'))['supplies']
for w in windows[:3]:
    actions=[r for r in steps if w<=r['ts']<w+180]
    print(time.strftime('%H:%M:%S',time.localtime(w)),[r['action'] for r in actions],sum(n for t,n in supply if w<=t<w+180))
    for r in actions:
        if r['action'] in ('look','buy'):
            try:s=json.loads(r['observation'])['result']
            except:continue
            print(r['action'],len(s),str(r['args'])[:110],*[line for line in s.splitlines() if '새청무' in line or '10개추정' in line][:2])
