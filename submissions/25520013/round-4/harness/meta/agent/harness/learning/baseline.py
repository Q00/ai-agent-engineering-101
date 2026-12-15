"""Chronological replay. Sale facts after each cutoff are evaluation labels only."""
import json,sys,statistics
import runner
sys.path.insert(0,str(runner.M))
import measure as m
def compare(cut):
    mem=json.loads((runner.C/'memory.json').read_bytes())
    events=[e for e in mem['settled'] if e.get('grade')]
    book=[r for r in m.rows(runner.INPUTS['book']) if r.get('ts',0)>0 and 'balance' in r and isinstance(r.get('bought'),list) and isinstance(r.get('sold'),list)]
    windows=sorted(set(r['opens_at'] for r in m.rows(runner.A/'data/look_windows.jsonl') if cut-10800<=r.get('opens_at',0)<cut-1200 and r.get('opened')))
    predictions=list(m.rows(runner.C/'predictions.jsonl'))
    for label,starts in [('before',windows),('after',[r['ts'] for r in predictions if cut<=r['ts']<=cut+9600])]:
        errors=[]
        for t in starts:
            current={}
            for row in book:
                if row['ts']>t: break
                for u in row.get('bought',[]): current[u['unit']]=u
                for u in row.get('expired',[])+row.get('sold',[]): current.pop(u['unit'],None)
            held=m.Counter(m.key(u) for u in current.values() if u.get('grade'))
            actual=m.Counter(m.key(e) for e in events if t<e['ts']<=t+1200)
            past=m.Counter(m.key(e) for e in events if t-86400<e['ts']<=t)
            if label=='after':held=next(p['held'] for p in predictions if p['ts']==t)
            for k,v in held.items():
                if v: errors.append(abs(actual[k]-min(v,past[k]/72)))
        print(label,'24h extrapolation MAE20',len(starts),len(errors),statistics.mean(errors) if errors else None)
if __name__=='__main__':compare(int(sys.argv[1]))
