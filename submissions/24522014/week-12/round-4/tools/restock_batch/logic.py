import httpx, time, json, math

# v11 (owner 2026-12-09, Round 4 ends 12-14 23:59 KST; stock left at the end is money spent):
# from 12-12 00:00 each SKU's target is cut to what we sold of it in the last 24 h (review.json sold24) times the days
# left until 12-14 18:00, rounded up (0 sold -> 0 bought); from 12-14 18:00 nothing is bought.
ROUND_B = 1797001200    # 12-12 00:00 KST
ALL_STOP = 1797238800   # 12-14 18:00 KST
def _now(): return time.time()

PLAN='stock_plan.json'
LOG='restock_log.json'

def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return d

def _save(p, o):
    with open(p, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False, indent=2)

def run(args, kit):
    if _now()>=ALL_STOP: return {'status':'round_end_stop','note':'12-14 18:00 KST 뒤에는 매입하지 않는다 (12-14 23:59 종료)'}
    h={'authorization':'Bearer '+kit.token('shop')}
    rs=httpx.get(kit.market+'/api/restock',headers=h,timeout=20).json()
    if not rs.get('open'): return {'status':'closed','opens_at':rs.get('opens_at')}
    closes=float(rs['closes_at']); opens=str(rs.get('opens_at'))
    log=_load(LOG,{}); rec=log.get(opens,{'spent':0,'bought':[]})
    if rec.get('stopped'): return {'status':'stopped','detail':rec['stopped']}
    plan=_load(PLAN,[])
    inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20).json().get('units',[])
    now=_now()
    if now>=ROUND_B:
        s24=(_load('review.json',{}) or {}).get('sold24') or {}
        left=max(0.0,(ALL_STOP-now)/86400)
        plan=[dict(t,target=min(int(t.get('target',0)),math.ceil(float(s24.get(t.get('sku'),0) or 0)*left))) for t in plan]
    unsold=sum(float(u.get('cost',0)) for u in inv if u.get('kind')=='food' and float(u.get('expires_at',0))>now)
    have={}
    for u in inv:
        if u.get('kind')=='food' and float(u.get('expires_at',0))>now:
            have[u['sku']]=have.get(u['sku'],0)+1
    spent_here=rec.get('spent',0)
    bought=[]; skipped=[]; keys=set(); grades=[]
    for t in plan:
        if len({b['sku'] for b in bought})>=12: break
        sku=t['sku']; need=min(5,int(t.get('target',0)))-have.get(sku,0)
        cap=min(30000,float(t.get('max_unit_cost',30000)))
        if need<=0: continue
        if time.time()>=closes-30: skipped.append({'sku':sku,'why':'window_closing'}); break
        got=0
        for _ in range(need+2):
            if got>=need: break
            if time.time()>=closes-30: skipped.append({'sku':sku,'why':'window_closing'}); break
            r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=30)
            if r.status_code==429:
                w=float(r.json().get('wait',10))+0.5
                time.sleep(w)
                if time.time()>=closes-30: skipped.append({'sku':sku,'why':'window_closing'}); break
                r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=30)
            if r.status_code!=402: skipped.append({'sku':sku,'why':'status','status':r.status_code}); continue
            q=r.json(); quote=q.get('quote'); units=q.get('units') or []; total=q.get('total')
            if units and isinstance(units[0],dict): keys|=set(units[0].keys()); grades+=[u.get('grade') for u in units if isinstance(u,dict)]
            try: totalv=float(total)
            except Exception: skipped.append({'sku':sku,'why':'total'}); continue
            if not isinstance(quote,str) or not quote or len(units)!=1: skipped.append({'sku':sku,'why':'quote_or_units'}); continue
            if any(not isinstance(u,dict) or u.get('kind')!='food' for u in units): skipped.append({'sku':sku,'why':'non_food'}); continue
            if any(str(u.get('grade'))=='C' for u in units): skipped.append({'sku':sku,'why':'grade_c'}); continue
            try: costs=[float(u['cost']) for u in units]; exps=[float(u['expires_at']) for u in units]
            except Exception: skipped.append({'sku':sku,'why':'fields'}); continue
            G=_load('grade_prices.json',{}).get(sku,{}); Tn=_load('tuning.json',{}); pf=float((Tn.get('sku_factor') or {}).get(sku,Tn.get('price_factor',1)) or 1)
            gm=[(float(G[str(u['grade'])])*pf*0.99-210)/1.12 for u in units if u.get('grade') is not None and str(u.get('grade')) in G]
            ucap=min(30000.0,min(gm)) if gm and len(gm)==len(units) and min(exps)-now>=168*3600 else cap   # v10: graded, 7+ days left: cap by the grade's price (12% rule as in market_review)
            if max(costs)>ucap or min(exps)-now<12*3600: skipped.append({'sku':sku,'why':'cap_or_expiry','cost':max(costs),'cap':int(ucap)}); continue
            gc=[((float(G[str(u['grade'])])*pf*0.99-210)/1.05,float(u['cost']),str(u['grade'])) for u in units if u.get('grade') is not None and str(u.get('grade')) in G]
            if any(c>m for m,c,_ in gc): skipped.append({'sku':sku,'why':'grade_cost','grades':[x[2] for x in gc],'cap':int(min(m for m,_,_ in gc))}); continue
            cost=sum(costs)
            if spent_here+totalv>100000: skipped.append({'sku':sku,'why':'restock_cap'}); break
            if unsold+cost>600000: skipped.append({'sku':sku,'why':'unsold_cap'}); break
            p=q.get('pay') or {}
            if not isinstance(p.get('to'),str): skipped.append({'sku':sku,'why':'no_pay_to'}); continue
            c=httpx.get(kit.market+'/api/chain',timeout=20)
            if c.status_code!=200: skipped.append({'sku':sku,'why':'chain'}); continue
            cj=c.json(); ma=cj.get('market_address'); cw=int(cj.get('credit_wei'))
            if not isinstance(ma,str) or p['to'].lower()!=ma.lower(): skipped.append({'sku':sku,'why':'recipient'}); continue
            wei=int(p.get('wei'))
            if wei!=int(totalv)*cw: skipped.append({'sku':sku,'why':'wei'}); continue
            try:
                tx=kit.pay(p['to'],wei,p.get('data','0x'),role='shop')
            except Exception as e:
                rec['stopped']={'sku':sku,'quote':quote,'error':str(e)}
                log[opens]=rec; _save(LOG,log)
                return {'status':'stopped','detail':rec['stopped']}
            rr=None
            for _ in range(3):
                rr=httpx.post(kit.market+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx},timeout=120)
                if rr.status_code!=503: break
                time.sleep(3)
            if rr is None or rr.status_code!=200:
                rec['stopped']={'sku':sku,'quote':quote,'tx':tx,'status':getattr(rr,'status_code',None)}
                log[opens]=rec; _save(LOG,log)
                return {'status':'stopped','detail':rec['stopped']}
            spent_here+=totalv; unsold+=cost
            have[sku]=have.get(sku,0)+1; got+=1
            item={'sku':sku,'qty':1,'cost':cost,'tx':tx,'grades':[u.get('grade') for u in units]}
            bought.append(item); rec.setdefault('bought',[]).append(item)
            rec['spent']=spent_here; log[opens]=rec; _save(LOG,log)
    return {'status':'done','bought':bought,'skipped':skipped,'spent':spent_here,'quote_unit_keys':sorted(keys),'quote_grades':grades}
