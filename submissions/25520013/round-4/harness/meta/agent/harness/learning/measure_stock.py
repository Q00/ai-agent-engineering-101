"""Offline measurement. All input mounts read-only. No network or shop credentials."""
import hashlib, json, math, re, time
from collections import Counter, defaultdict
from pathlib import Path
from bisect import bisect_right
from statistics import median
import sealed_ledger

DAY=86400
END=1797260340
def read(name, default=None):
    try: return json.loads(Path(name).read_bytes())
    except FileNotFoundError: return default

def rows(name, size=0):
    p=Path(name)
    if not p.exists(): return
    with p.open('rb') as f:
        if size and p.stat().st_size>size:
            f.seek(-size,2)
            f.readline()
        for line in f:
            try: yield json.loads(line)
            except ValueError: continue

def key(u):
    return u['sku']+'/'+u['grade']

def version(stock,prices):
    return hashlib.sha256(json.dumps(sorted((u['unit'],u['sku'],u['grade'],prices.get(u['unit'],{}).get('price')) for u in stock)).encode()).hexdigest()[:16]

def ledger():
    paid={p['unit']:p for p in read('old',{}).get('settled',[]) if p['ts']>=time.time()-7*DAY}
    supply=[]
    expiry={}
    seen=set()
    gap=None
    for e in rows('ledger'):
        if not sealed_ledger.is_ours(e['data']) or e['seq'] in seen: continue
        seen.add(e['seq'])
        d=sealed_ledger.hydrate(e,'sealed')['data']
        t=e['ts']
        if e['kind']=='settle' and not d.get('unit') and t>time.time()-DAY and gap is None: gap=t
        if e['kind']=='settle' and d.get('unit') and d.get('order'):
            paid[d['unit']]=dict(ts=t,**{k:d.get(k) for k in ('order','unit','buyer','amount','sku','grade')})
        if e['kind']=='supply': supply.append((t,d))
        if e['kind']=='expire': expiry.update(dict.fromkeys(d['units'],t))
    return paid,sorted(supply,key=lambda x:x[0]),expiry,gap

def history(now,stock,paid,supply,expiry,book):
    end={**expiry,**{i:x['ts'] for i,x in paid.items()}}
    start={i:t for t,d in supply for i in d['units']}
    units={}
    for r in book:
        for field in ('bought','sold','expired'):
            if not isinstance(r.get(field),list): continue
            for u in r[field]:
                i=u['unit']
                units[i]=u
                if field=='bought': start.setdefault(i,r['ts'])
                else: end.setdefault(i,r['ts'])
    units.update({u['unit']:u for u in stock})
    spans=[]
    grades=defaultdict(list)
    for r in rows('grades'):
        for i,g in r['changes'].items(): grades[i].append((r['ts'],g))
    for i,u in units.items():
        right=min(now,end.get(i,now))
        left=max(now-3*DAY,start.get(i) or u.get('supplied_at') or ((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or right)
        if right<=left: continue
        g=paid.get(i,{}).get('grade') or u.get('grade')
        if not g: continue
        changes=grades[i]
        initial=changes[0][1] if changes else g
        for stamp,nxt in changes+[(right,None)]:
            stamp=min(stamp,right)
            if stamp>left:
                spans.append((left,stamp,u['sku']+'/'+initial,i,u.get('cost') or 0,u.get('kind')=='goods'))
                left=stamp
            initial=nxt
    return units,spans

def accounting(now,spans,units,paid,supply,expiry):
    start=now-DAY
    stats=defaultdict(Counter)
    goods=[]
    for a,b,k,i,c,g in spans:
        if b>start: stats[k]['unit_h']+=(b-max(start,a))/3600
        if g: goods.append((a,b,k,c))
    for i,t in expiry.items():
        if start<t<=now and i in units:
            s=stats[key(units[i])]
            s['expired']+=1
            s['loss']+=units[i]['cost']
    for i,r in paid.items():
        if not r.get('grade') or not r.get('sku'): continue
        s=stats[key(r)]
        if now-21600<r['ts']<=now: s['sales6']+=1
        if start<r['ts']<=now:
            s['sales']+=1
            s['revenue']+=r['amount']
            if i in units: s['cost']+=units[i]['cost']
            else: s['unknown_cost']+=1
    approved={r['id']:r for r in read('approved',[])}
    refunds={}
    for r in read('done',[]):
        m=re.search(r'o-[a-f0-9]{12}',r['id'])
        if m and r['id'] in approved:
            refunds[m[0]]=dict(ts=r['ts'],credits=approved[r['id']]['credits'])
    for r in paid.values():
        f=refunds.get(r['order'])
        if f and start<f['ts']<=now and r.get('grade'): stats[key(r)]['refund']+=f['credits']
    quotes=defaultdict(list)
    for q in rows('quotes'):
        if not q.get('preview') and q.get('pass_checks') and 'storage' in q.get('storage_fields',{}):
            fee=q['storage_fields']['storage']
            quotes[q['sku'],q['quantity'],q['total']-fee].append((q['ts'],fee))
    prev=None
    charges=[]
    for t,d in supply:
        if start<t<=now:
            for i in d['units']:
                if i in units:
                    u=units[i]
                    k=u['sku']+'/'+((u.get('cert') or {}).get('cert',{}).get('grade') or u['grade'])
                    stats[k]['purchased']+=u['cost']
            matches=[fee for stamp,fee in quotes[d['sku'],d['qty'],d['total']] if 0<=t-stamp<=20]
            fee=matches[0] if len(matches)==1 else None
            charges.append(dict(ts=t,storage=fee))
            if fee and prev:
                w=Counter()
                for a,b,k,c in goods: w[k]+=c*max(0,min(t,b)-max(prev,a))
                if sum(w.values()):
                    total=sum(w.values())
                    for k,v in w.items():
                        if v: stats[k]['storage_alloc']+=fee*v/total
        prev=t
    for k,s in stats.items():
        if not s['unknown_cost']:
            s['contribution']=round(.99*s['revenue']-210*s['sales']-s['cost']-s['loss']-s['storage_alloc']-s['refund'],2)
    return stats,refunds,charges

def band(t):
    return int((t+32400)%DAY//21600)

def split(a,b):
    while a<b:
        edge=min(b,((a+32400)//21600+1)*21600-32400)
        yield band(a),(edge-a)/3600
        a=edge

def quantile(mu,p):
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

def model(now,spans,paid,units,targets):
    moves=defaultdict(Counter)
    for a,b,k,*_ in spans:
        moves[k][a]+=1
        moves[k][b]-=1
    for i,r in paid.items():
        if r.get('grade') and now-3*DAY<=r['ts']<=now: moves[key(r)][r['ts']]+=0
    sales=defaultdict(list)
    for i,r in paid.items():
        if r.get('grade'): sales[key(r),r['ts']].append((r['amount'],units.get(i,{}).get('cost')))
    hours=Counter()
    n=Counter()
    intervals=defaultdict(list)
    for k,m in moves.items():
        count=0
        last=None
        for t,delta in sorted(m.items()):
            if count>0 and t>last:
                state=min(2,count)
                for h,d in split(last,t):
                    hours[k,h,state]+=d
                n[k,band(t-.001),state]+=len(sales[k,t])
                intervals[k].append((last,t,state,sales[k,t]))
            count+=delta
            last=t
    pooled=Counter()
    pooled_h=Counter()
    for (k,h,s),v in hours.items():
        pooled[k[-1],h,s]+=n[k,h,s]
        pooled_h[k[-1],h,s]+=v
    mean=sum(n.values())/max(1,sum(hours.values()))
    market=read('market',{})
    public={key(r):r for r in market.get('market_shares',[]) if r.get('grade') and r.get('sku')
            and 0<=now-market.get('as_of',0)<=1800 and r.get('market_units',0)>0}
    requests=read('requests',{}).get('requests',[])
    unmet=defaultdict(set)
    for r in requests:
        if (now-21600<r.get('ts',0)<=now and not r.get('ambiguous') and r.get('sku') and r.get('customer')
            and not r.get('offered') and not r.get('settled')):
            unmet[r['sku'],r.get('grade')].add(r['customer'])
    prior_market=Counter()
    prior_own=Counter()
    for e in rows('ledger'):
        d=e['data']
        if e['kind']=='settle' and now-2*DAY<=e['ts']<now-DAY and d.get('sku') and d.get('grade'):
            prior_market[key(d)]+=1
    for r in paid.values():
        if now-2*DAY<=r['ts']<now-DAY and r.get('sku') and r.get('grade'):
            prior_own[key(r)]+=1
    forecasts={}
    for k in sorted(set(moves)|set(targets)):
        state=min(2,max(1,targets[k]))
        # Integrate over all positive inventory levels before shrinking sparse cells.
        sku,grade=k.split('/')
        sold=sum(n[k,h,j] for h in range(4) for j in (1,2))
        exposure=sum(hours[k,h,j] for h in range(4) for j in (1,2))
        r=public.get(k,{})
        market24=r.get('market_units',0)
        own24=r.get('own_units',0)
        share=min(1,own24/market24) if market24 else None
        p_share=min(1,(prior_own[k]+own24)/(prior_market[k]+market24)) if market24 else None
        market_rate=market24*p_share/24 if p_share is not None else None
        # Ambiguous product requests excluded. Allocate unspecified grades once by market mix.
        exact=unmet[sku,grade]
        unspecified=unmet[sku,None]-exact
        volume=sum(public.get(sku+'/'+g,{}).get('market_units',0) for g in 'ABC')
        weight=market24/volume if volume else 1/3
        missed=len(exact)+len(unspecified)*weight
        prior=sold+(12*market_rate if market_rate is not None else 0)
        duration=exposure+(12 if market_rate is not None else 0)
        # Unconverted inquiries add weak evidence only. Do not add them as sales.
        if missed:
            prior+=missed*.5
            duration+=3
        rate=(prior+2*mean)/(duration+2)
        def predict(stop):
            total=0
            for h,d in split(now,stop):
                cell=k[-1],h,state
                base=(pooled[cell]+6*mean)/(pooled_h[cell]+6)
                # In an empty shelf state, use all historical in-stock hours.
                states=(state,) if targets[k]>0 else (1,2)
                nh=sum(n[k,h,j] for j in states)
                eh=sum(hours[k,h,j] for j in states)
                total+=d*(nh+12*rate+base)/(eh+13)
            return total
        mu=predict(END)
        # Approximate lower predictive bound includes rate uncertainty as well as count noise.
        lower=max(0,math.floor(mu-1.282*math.sqrt(mu+mu*mu/(prior+1))))
        forecasts[k]=dict(mid=quantile(mu,.5),low=min(lower,quantile(mu,.1)),mean=round(mu,3),
            n=sold,hours=round(exposure,2),basis2=dict(market24=market24,own24=own24,
            share=round(share,4) if share is not None else None,market48=prior_market[k]+market24,own48=prior_own[k]+own24,sold72=sold,hours72=round(exposure,2),
            unmet6=len(exact|unspecified),weighted_unmet=round(missed,2),as_of=market.get('as_of')),
            next20=round(predict(min(END,now+1200)),4),next3=round(predict(min(END,now+10800)),4))
    return forecasts,intervals

def prices_test(intervals):
    changes=defaultdict(list)
    for r in rows('price_log'):
        v=r.get('applied') or []
        if r.get('status')=='applied' and v and r.get('grade'):
            changes[key(r)].append((r['ts'],v[0] if min(v)==max(v) else None))
    result=[]
    for k,events in changes.items():
        cells=defaultdict(Counter)
        for (t0,old),(t,p) in zip(events,events[1:]):
            if not p or not old or t-t0>21600: continue
            stop=min(t+1200,next((s for s,_ in events if s>t),t+1200))
            for a,b,state,receipts in intervals[k]:
                lo,hi=max(t,a),min(stop,b)
                if hi<=lo: continue
                for h,d in split(lo,hi):
                    c=cells[h,state,p!=old]
                    c['hours']+=d
                    c[t]=1
                if hi==b:
                    c=cells[band(b-.001),state,p!=old]
                    for amount,cost in receipts:
                        if amount!=p or cost is None: c['conflict']+=1
                        else:
                            c['sales']+=1
                            c['gross']+=amount
                            c['net']+=amount*.99-210-cost
        for h in range(4):
            for s in (1,2):
                pair=[cells[h,s,flag] for flag in (False,True)]
                if all(sum(isinstance(x,(float,int)) for x in c)>=5 and c['hours']>=1 and c['sales']>=3 and not c['conflict'] for c in pair):
                    result.append(dict(item=k,band=h,state=s,keep_change=[dict(hours=round(c['hours'],2),sales=c['sales'],revenue_h=round(c['gross']/c['hours']),margin_h=round(c['net']/c['hours'])) for c in pair]))
    return result

def customers(now,paid,refunds,stats,available):
    visits=defaultdict(list)
    by_unit=defaultdict(list)
    talks=defaultdict(list)
    for t in rows('talk'):
        if now-7*DAY<t['ts']<=now: talks[t.get('from')].append(t)
    for d in rows('demand'):
        if not now-7*DAY<d.get('ts',0)<=now: continue
        name=d.get('from')
        if not name: continue
        talk=min((t for t in talks[name] if 0<=t['ts']-d['ts']<=20 and (not d.get('th') or hashlib.sha256(t.get('text','')[:300].encode()).hexdigest()[:24]==d['th'])),key=lambda x:x['ts'],default={})
        text=talk.get('text') or d.get('text','')
        r=dict(ts=d['ts'],conditions=[x for x in ('가격','등급','기한','용량','배송','환불','재고','서명') if x in text],
               quote=list(zip(d.get('skus_offered') or [],d.get('prices_offered') or [])),
               unit=d.get('unit'),signed=d.get('order_signed'),source=d.get('th'))
        visits[name].append(r)
        if r['unit'] and r['signed']: by_unit[name,r['unit']].append(r)
    for p in sorted(paid.values(),key=lambda x:x['ts']):
        name=p.get('buyer')
        if not name or p['ts']<=now-7*DAY: continue
        quoted=[x for x in by_unit[name,p['unit']] if x['ts']<=p['ts']]
        if quoted: r=quoted[-1]
        else:
            r=dict(unit=p['unit'],ts=p['ts'])
            visits[name].append(r)
        r.update(order=p['order'],paid=p['ts'],amount=p['amount'],refund=refunds.get(p['order']))
    for name,events in visits.items():
        events.sort(key=lambda x:x['ts'])
        for i,e in enumerate(events):
            if e.get('paid'):
                e['return_ts']=next((x['ts'] for x in events[i+1:] if x['ts']>e['paid']),None)
    missed=[]
    for r in read('requests',{}).get('requests',[]):
        if now-21600<r['ts']<=now and r.get('sku') and not r.get('ambiguous'):
            k=r['sku']+'/'+(r.get('grade') or '?')
            stats[k]['requests6']+=r.get('count',1)
            if r.get('unavailable'): stats[k]['stockout6']+=1
            if not r.get('offered') and not r.get('settled'):
                stats[k]['unmet6']+=1
                missed.append(k)
            if r.get('customer'):
                events=visits[r['customer']]
                match=next((e for e in events if e['ts']==r['ts']),None)
                if match is None:
                    match={'ts':r['ts']}
                    events.append(match)
                match.setdefault('requests',[]).append({x:r.get(x) for x in ('sku','grade','alternatives','offered','settled')})
    due=[]
    for name,r in read('regulars',{}).get('buyers',{}).items():
        t=r.get('next_expected_ts')
        if t and now<=t<now+3600 and r.get('our_n',0)>=2 and r['last_ts']>=now-7*DAY and r.get('skus'):
            sku=max(r['skus'],key=r['skus'].get)
            due.append((int(t),name,sku,available[sku]))
    return visits,sorted(due),missed

def decisions(now,paid,book,complete):
    indexed={}
    previous=''
    for a in rows('react',7000000):
        if a.get('ts',0)<now-DAY: continue
        indexed[a['ts'],a.get('action')]=(a,previous)
        previous=a.get('observation') or ''
        try: previous=json.loads(previous).get('result','')
        except (ValueError,TypeError,AttributeError): pass
        previous=str(previous)
    steps={}
    seen=set()
    outcomes=defaultdict(dict)
    for e in rows('episodes'):
        if e.get('kind')=='step' and now-DAY<e['ts']<=now: steps[e['id']]=e
        if e.get('kind') in ('context','after20','after180'):
            seen.add((e['id'],e['kind']))
            outcomes[e['id']][e['kind']]=e
    fresh=[]
    cases=defaultdict(dict)
    times=[r['ts'] for r in book]
    for i,e in steps.items():
        t=e['ts']
        a,previous=indexed.get((t,e['action']),({},''))
        if not a or not previous and e['action']!='look': continue
        def add(kind,**kw):
            if (i,kind) not in seen:
                event=dict(id=i,kind=kind,ts=t,**kw)
                fresh.append(event)
                outcomes[i][kind]=event
        candidates=[s.strip() for s in previous.splitlines() if any(word in s for word in ('→','후보','비교','개추정','개견적','미충족','후속시','하단','마감수요'))]
        args=a.get('args') or {}
        add('context',candidates=candidates,reason=str(a.get('thought') or args.get('why',''))[:240],
            selected={k:args[k] for k in ('sku','grade','items','mode','credits') if k in args})
        for minutes in (20,180):
            stop=t+minutes*60
            kind='after'+str(minutes)
            if complete<stop or (i,kind) in seen: continue
            matched=[p for p in paid.values() if t<p['ts']<=stop]
            j,l=bisect_right(times,t)-1,bisect_right(times,stop)-1
            cash=book[l]['balance']-book[j]['balance'] if 0<=j<l and t-times[j]<1200 and stop-times[l]<1200 else None
            sku=args.get('sku')
            add(kind,observed_at=now,sales=len(matched),item_sales=sum(p['sku']==sku for p in matched) if sku else None,
                revenue=sum(p['amount'] for p in matched),cash=cash,failed=e['reported_failure'])
        if e['action'] not in ('buy','price','customers','forum','card_writer'): continue
        result=outcomes[i].get('after180') or outcomes[i].get('after20')
        if not result: continue
        count=result['item_sales'] if result['item_sales'] is not None else result['sales']
        tag='failure' if result['failed'] else 'success' if count else None
        if tag:
            cases[e['state']][tag]=dict(id=i,action=e['action'],minutes=int(result['kind'][5:]),sales=count,
                observation='호출 실패' if tag=='failure' else '이후 판매',hypothesis='동시 변경 영향 미분리')
    return fresh,cases

def errors(now,paid,complete):
    seen={(x['ts'],x['horizon']) for x in rows('errors')}
    result=[]
    for f in rows('predictions'):
        for horizon in (1200,10800,END-f['ts']):
            stop=f['ts']+horizon
            if stop>complete or stop>END or (f['ts'],horizon) in seen: continue
            seen.add((f['ts'],horizon))
            y=Counter(key(p) for p in paid.values() if p.get('grade') and f['ts']<p['ts']<=stop)
            field={1200:'next20',10800:'next3'}.get(horizon,'mid')
            result.append(dict(ts=f['ts'],horizon=horizon,observed=now,actual=dict(y),
                error={k:round(y[k]-min(v[field],f['held'][k]),4) for k,v in f['forecast'].items() if f['held'].get(k)}))
    return sorted(result,key=lambda x:x['ts']+x['horizon'])

def compute(now):
    t0=time.monotonic()
    book=[a for a in rows('book') if a.get('ts',0)>now-4*DAY and 'balance' in a]
    path=max((p for p in (Path('stock'),Path('live_stock')) if p.is_file()),key=lambda p:p.stat().st_mtime_ns)
    snapshot=read(path)['units']
    stock=list(snapshot.values()) if isinstance(snapshot,dict) else snapshot
    prices=read('prices')
    reserved=read('reserved',{})
    paid,supply,expiry,gap=ledger()
    latest=max((e['ts'] for e in rows('ledger',65536)),default=0)
    if gap and gap>now-DAY: latest=min(latest,gap-.001)
    available=Counter()
    held=Counter()
    grade_changes={}
    for u in stock:
        i=u['unit']
        grade_changes[i]=u.get('grade')
        if i in paid or i in expiry or not u.get('grade') or (u.get('expires_at') or END+1)<=now or reserved.get(i,{}).get('until',0)>now: continue
        available[u['sku']]+=1
        held[key(u)]+=1
    units,spans=history(now,stock,paid,supply,expiry,book)
    stats,refunds,charges=accounting(now,spans,units,paid,supply,expiry)
    visits,due,missed=customers(now,paid,refunds,stats,available)
    lots=[x for x in rows('lots') if now-21600<x['ts']<=now and x.get('grade') in ('A','B','C')]
    for x in lots:
        held[key(x)]+=0
        stats[key(x)]['lot_unmet']=x.get('unmet',0)
    for r in read('requests',{}).get('requests',[]):
        if r.get('sku') and not r.get('ambiguous'):
            for grade in ('A','B','C'): held[r['sku']+'/'+grade]+=0
    forecast,intervals=model(now,spans,paid,units,held)
    fresh,cases=decisions(now,paid,book,latest)
    look=read('look',{})
    win=look.get('window',{}).get('opens_at') or 0
    # The wake monitor sees the published opening even while the shop sleeps.
    wake=read('wake',{}).get('window',{})
    if 0<=now-wake.get('now',0)<360 and wake.get('opens_at'):
        win=max(win,wake['opens_at'])
    stock_id=version([u for u in stock if u.get('grade') and u['unit'] not in paid and u['unit'] not in expiry and (u.get('expires_at') or END+1)>now and reserved.get(u['unit'],{}).get('until',0)<=now],prices)
    stock_only=hashlib.sha256(json.dumps(sorted((u['unit'],u['sku'],u['grade']) for u in stock if u.get('grade') and u['unit'] not in paid and u['unit'] not in expiry and (u.get('expires_at') or END+1)>now and reserved.get(u['unit'],{}).get('until',0)<=now)).encode()).hexdigest()[:16]
    info=dict(stock_only=stock_only,stock_source=str(path),ts=now,expires=min(now+180,END),version=stock_id,due=due[:4],forecast=forecast,cases=cases,
              prices=prices_test(intervals),window=win,held=dict(held))
    prev=read('previous',{})
    changed=prev.get('version')!=stock_id or prev.get('count')!=len(paid) or prev.get('missed')!=missed
    analysis=None
    if changed and win and win>prev.get('window',0) and win-100<=now<min(END,win+180):
        t=time.monotonic()
        def matches(k):
            sku,grade=k.split('/')
            if grade=='?': return available[sku]
            if grade.startswith('!'): return available[sku]-held[sku+'/'+grade[1:]]
            return held[k]
        gaps=[k for k in missed if matches(k)]
        mismatches=[]
        for a in rows('react',1500000):
            if a.get('ts',0)<now-3600 or a.get('action')!='forum': continue
            text=(a.get('args') or {}).get('text','')
            for sku in re.findall('G[a-f0-9]{8}',text):
                if not available[sku] and not any(word in text for word in ('품절','재고 없음','매진')): mismatches.append(sku)
                for grade,amount in re.findall(sku+r'[^G\n]{0,12}?([ABC])(?:등급)?[^0-9\n]{0,6}([\d,]+)크레딧',text):
                    actual={prices.get(u['unit'],{}).get('price') for u in stock if u['sku']==sku and u['grade']==grade}
                    if amount.replace(',','').isdigit() and int(amount.replace(',','')) not in actual:
                        mismatches.append(sku+'/'+grade)
        risk=sorted((k for k,v in held.items() if v>forecast[k]['mid']),key=lambda k:-(held[k]-forecast[k]['mid']))
        lot_gaps=[key(x) for x in lots if x.get('expires',0)>now and x.get('unmet') and any(o.get('delta_mid',0)>0 for o in x.get('options',[]))]
        analysis=dict(ts=now,window=win,version=stock_id,expires=min(now+1200,win+180,END),count=len(paid),missed=missed,
                      price_review=risk,buy_review=[k for k,n in Counter(missed+lot_gaps).most_common() if not available[k.split('/')[0]]],
                      response_review=gaps,forum_review=mismatches,small_calls=0,large_calls=0,
                      ms=round(1000*(time.monotonic()-t),2),pipeline_ms=round(1000*(time.monotonic()-t0),2))
    advice=analysis or prev
    if advice.get('window')==win and advice.get('version')==stock_id and advice.get('missed')==missed and advice.get('expires',0)>now: info['advice']=advice
    return dict(info=info,memory=dict(ts=now,visits=visits,stats=stats,charges=charges,settled=list(paid.values()),
                supplies=[(t,d['qty']) for t,d in supply],grade_source='observed or last known',ledger_at=latest),
                events=fresh,grades=grade_changes,analysis=analysis,errors=errors(now,paid,latest),
                elapsed_ms=round(1000*(time.monotonic()-t0),2))

if __name__=='__main__':
    print(json.dumps(compute(int(time.time())),ensure_ascii=False))

