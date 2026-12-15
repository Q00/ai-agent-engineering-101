from pathlib import Path
p=Path('measure_open.py')
s=p.read_text().replace("    forecasts={}","""    market=read('market',{})
    public={key(r):r for r in market.get('market_shares',[]) if r.get('grade') and r.get('sku')
            and 0<=now-market.get('as_of',0)<=1800 and r.get('market_units',0)>0}
    requests=read('requests',{}).get('requests',[])
    unmet=defaultdict(set)
    for r in requests:
        if (now-21600<r.get('ts',0)<=now and not r.get('ambiguous') and r.get('sku') and r.get('customer')
            and not r.get('offered') and not r.get('settled')):
            unmet[r['sku'],r.get('grade')].add(r['customer'])
    forecasts={}""")
start=s.index('        def predict(stop):')
stop=s.index('    return forecasts,intervals',start)
s=s[:start]+"""        # Integrate over all positive inventory levels before shrinking sparse cells.
        sku,grade=k.split('/')
        sold=sum(n[k,h,j] for h in range(4) for j in (1,2))
        exposure=sum(hours[k,h,j] for h in range(4) for j in (1,2))
        r=public.get(k,{})
        market24=r.get('market_units',0)
        own24=r.get('own_units',0)
        share=min(1,own24/market24) if market24 else None
        market_rate=market24*share/24 if share is not None else None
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
            share=round(share,4) if share is not None else None,sold72=sold,hours72=round(exposure,2),
            unmet6=len(exact|unspecified),weighted_unmet=round(missed,2),as_of=market.get('as_of')),
            next20=round(predict(min(END,now+1200)),4),next3=round(predict(min(END,now+10800)),4))
""" + s[stop:]
Path('measure_pool.py').write_text(s)
s=Path('runner.py').read_text().replace("INPUTS=dict(wake=", "INPUTS=dict(market=D/'market_observations.json',wake=").replace("HERE/'measure_open.py'","HERE/'measure_pool.py'")
Path('runner_pool.py').write_text(s)
