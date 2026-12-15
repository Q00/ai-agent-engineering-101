from pathlib import Path
p=Path('measure.py')
s=p.read_text().replace('def model(now,spans,paid,units,targets):','''def quantile(mu,p):
    # Discrete predictive counts. Use a normal approximation for the large tail.
    if mu>500:
        return int(mu+0.5-(1.28155*math.sqrt(mu) if p<0.5 else 0))
    term=math.exp(-mu)
    cdf=term
    k=0
    while cdf<p and k<2000:
        k+=1
        term*=mu/k
        cdf+=term
    return k

def model(now,spans,paid,units,targets):''')
s=s.replace('mid=round(mu,2),low=round(max(0,mu-1.28*math.sqrt(mu)),2)','mid=quantile(mu,.5),low=quantile(mu,.1),mean=round(mu,3)')
s=s.replace("d=sealed_ledger.hydrate(e,'sealed')['data']", """d=sealed_ledger.hydrate(e,'sealed')['data']""")
s=s.replace("seen=set()\n    for e in rows('ledger'):", "seen=set()\n    gap=None\n    for e in rows('ledger'):")
s=s.replace("if e['kind']=='settle' and d.get('unit')", "if e['kind']=='settle' and not d.get('unit') and gap is None: gap=t\n        if e['kind']=='settle' and d.get('unit')")
s=s.replace("key=lambda x:x[0]),expiry", "key=lambda x:x[0]),expiry,gap")
s=s.replace('paid,supply,expiry=ledger()', 'paid,supply,expiry,gap=ledger()')
s=s.replace("available=Counter()", "if gap and gap>now-DAY: latest=min(latest,gap-.001)\n    available=Counter()")
s=s.replace("if r['ts']>=time.time()-7*DAY","if r['ts']>=time.time()-7*DAY")
s=s.replace("if changed and win and win!=prev.get('window') and now<END:", "if changed and win and win>prev.get('window',0) and now<END:")
s=s.replace("if advice.get('version')==stock_id and", "if advice.get('window')==win and advice.get('version')==stock_id and")
s=s.replace("if now-21600<r['ts']<=now and r.get('sku'):", "if now-21600<r['ts']<=now and r.get('sku'):")
s=s.replace("for name,r in read('regulars',{}).get('buyers',{}).items():", "for name,r in read('regulars',{}).get('buyers',{}).items():")
s=s.replace("for r in rows('price_log'):", "for r in rows('price_log'):")
s=s.replace("if not p or not old or t-t0>21600: continue","if not p or not old or t-t0>21600: continue")
s=s.replace("for a,b,state,receipts in intervals[k]:\n                lo", "for a,b,state,receipts in intervals[k]:\n                lo")
s=s.replace("if not name: continue", "if not name: continue")
s=s.replace("if changed and win", "if changed and win")
s=s.replace("if gap and gap>now-DAY: latest=min(latest,gap-.001)","if gap and gap>now-DAY: latest=min(latest,gap-.001)")
s=s.replace("stats[key(x)]['lot_unmet']=x.get('unmet',0)","stats[key(x)]['lot_unmet']=x.get('unmet',0)")
s=s.replace("risk=[k for k,v in held.items() if v>forecast[k]['mid']]", """risk=sorted((k for k,v in held.items() if v>forecast[k]['mid']),key=lambda k:-(held[k]-forecast[k]['mid']))
        lot_gaps=[key(x) for x in lots if x.get('unmet') and any(o.get('delta_mid',0)>0 for o in x.get('options',[]))]""")
s=s.replace("buy_review=[k for k in set(missed) if not available[k.split('/')[0]]]", "buy_review=sorted({k for k in missed+lot_gaps if not available[k.split('/')[0]]})")
s=s.replace("if e['action'] not in ('buy','price','customers','forum','card_writer'): continue", "if e['action'] not in ('buy','price','customers','forum','card_writer'): continue")
s=s.replace("if tag:\n            cases", "if tag:\n            cases")
p.write_text(s)
