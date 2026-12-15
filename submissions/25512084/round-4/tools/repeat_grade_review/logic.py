import json,time,statistics,math
from collections import defaultdict

def select(history,items,now,limit):
    wanted={(r['sku'],r['grade'].upper()):r['price'] for r in items}
    if not wanted or len(wanted)>12 or any(type(p) is not int or p<=0 for p in wanted.values()): raise ValueError('invalid items')
    groups=defaultdict(list); latest={}; seen=set(); newest=0
    for r in history.get('settlements',[]):
        try:
            t=float(r['timestamp']); n=int(r['seq']); p=int(r['amount']); b=r['buyer_id']; sku=r['sku']; grade=str(r['grade']).upper()
        except (ValueError,TypeError,KeyError): continue
        if not isinstance(b,str) or not b or not isinstance(sku,str) or n in seen or not math.isfinite(t) or not 0<t<=now or p<=0: continue
        seen.add(n); newest=max(newest,t)
        latest[b,sku]=max(t,latest.get((b,sku),0))
        if (sku,grade) in wanted and t>=now-14*86400: groups[b,sku,grade].append((t,p))
    out=[]
    for (b,sku,g),rows in groups.items():
        rows.sort(); stamps=[]
        for t,_ in rows:
            if not stamps or t-stamps[-1]>=1800: stamps.append(t)
        if len(stamps)<3: continue
        gap=statistics.median(v-u for u,v in zip(stamps,stamps[1:])); elapsed=now-latest[b,sku]; median=statistics.median(p for _,p in rows)
        if elapsed<gap or elapsed>3*gap or wanted[sku,g]>median: continue
        out.append({'buyer_id':b,'sku':sku,'grade':g,'purchase_sessions':len(stamps),'median_paid':median,'listed_price':wanted[sku,g],'hours_since_any_grade_purchase':round(elapsed/3600,2),'median_gap_hours':round(gap/3600,2)})
    out.sort(key=lambda x:(-x['purchase_sessions'],x['hours_since_any_grade_purchase'],x['buyer_id']))
    return {'history_cursor':history.get('last_seq'),'newest_usable_settle_age_hours':round((now-newest)/3600,2) if newest else None,'candidates':out[:limit],'candidate_count':len(out),'notice':'과거 공개 정산에 근거한 검토 후보일 뿐 현재 수요·연락 동의·신원 증명이 아닙니다.'}

def run(args,kit):
    with open('data/customer_history.json',encoding='utf8') as f: history=json.load(f)
    return select(history,args.get('items',[]),time.time(),max(1,min(20,int(args.get('limit',5)))))
