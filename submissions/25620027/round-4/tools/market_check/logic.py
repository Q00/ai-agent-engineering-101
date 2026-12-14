import fcntl,json,os,re,runpy,sqlite3,statistics,tempfile,time
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
import httpx

RECENT=21600
FULL=86400
MIN=3
KST=timezone(timedelta(hours=9))
SOURCE='/api/ledger'
SKU=re.compile(r'G[0-9a-f]{8}',re.I)
FOCUS={'Gab7c8b3d','G02f9f99c','G35745411','G5c96ee78'}
FOCUSED={'inventory','stock','sellable_stock','stock_focus','supply_candidates'}
RPC='https://rpc-testnet.maroo.io'
TX=re.compile('0x[0-9a-fA-F]{64}')

# ---- 주인 목록·현재 재고로 세우는 입고 계획
def projected_plan(root,get):
    w=get('/api/restock')
    p=root/'owner-buy-list.json'
    rows=json.loads(p.read_bytes()) if p.is_file() else []
    units=get('/api/inventory').get('units')
    if not isinstance(units,list):return {'window_closed':True,'error':'inventory_source_unavailable'}
    stamp=w.get('now',0)
    counts=Counter(u['sku'] for u in units if isinstance(u,dict) and u.get('sku') and
                   u.get('status','stock')=='stock' and (u.get('expires_at') is None or u['expires_at']>stamp))
    selected=[{'sku':r['sku'],'qty':r['qty']-counts[r['sku']]} for r in rows
              if isinstance(r,dict) and isinstance(r.get('sku'),str) and
              type(r.get('qty')) is int and r['qty']>counts[r['sku']]]
    return {'window_closed':not w.get('open'),'opens_at':w.get('opens_at'),
            'closes_at':w.get('closes_at'),'miss_plan':selected,'sales_plan':[]}

# ---- 원래의 시장 점검: 장부 동기화, 시장 조회, 시세, 규칙 점검, 다음 기상 시각
def read_plain(p,d):
    return json.loads(p.read_text()) if p.exists() else d

def save_tmp(p,obj):
    with tempfile.NamedTemporaryFile(mode='w',dir=p.parent,delete=False) as f:
        n=f.name
        try:
            json.dump(obj,f,ensure_ascii=False);f.flush();os.replace(n,p)
        finally:
            if os.path.exists(n):os.unlink(n)

def stamp(x):
    try:return int(float(x))
    except (TypeError,ValueError,OverflowError):
        try:return int(datetime.fromisoformat(x.replace('Z','+00:00')).timestamp())
        except (AttributeError,ValueError,OverflowError):return None

def ok(x):
    return isinstance(x,dict) and not (x.get('error') or x.get('errors') or any(x.get(k) is False for k in ('ok','synced','ledger_synced')))

def wake_target(status,now):
    if not ok(status):return None,None
    opened=status.get('open');close=stamp(status.get('closes_at'));start=stamp(status.get('opens_at'));nxt=stamp(status.get('next_opens_at'))
    if opened is False:
        for t in (nxt,start):
            if t is not None and t+5>now:return t+5,'다음 공급 시작 +5초'
    elif opened is True:
        if nxt is not None and nxt>now and (close is None or nxt>=close):return nxt+5,'다음 공급 시작 +5초'
        if close is not None and close+3>now:return close+3,'공급 종료 +3초에 다음 창 확인'
    return None,None

def wake_schedule(status,clock,refresh):
    now=int(clock());target,reason=wake_target(status,now)
    close=stamp(status.get('closes_at')) if ok(status) else None
    if target is None or (status.get('open') is True and close is not None and close<=now):
        fresh=refresh();now=int(clock());target,reason=wake_target(fresh,now)
    if target is None:target,reason=now+120,'공식 다음 창 미확인, 다시 점검'
    seconds=max(30,min(3600,target-now))
    if seconds!=target-now:reason+=(' (최소 30초 적용)' if target-now<30 else ' (최대 3600초 적용)')
    return seconds,now+seconds,reason

def events(root):
    with sqlite3.connect((root/'trades.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        rows=[dict(x) for x in db.execute('SELECT * FROM events ORDER BY ts')]
    for r in rows:
        ref=str(r.get('ref') or '')
        if r['kind']=='sale':
            r['sku']=r.get('sku') or ref
            if str(r.get('id','')).startswith('ledger'):r['unit']=str(r['id']).rsplit(':',1)[-1]
        elif r['kind']=='quote':
            try:
                d=json.loads(ref)
                for k in ('task','unit','sku'):
                    if isinstance(d,dict) and k in d:r[k]=d[k]
            except ValueError:pass
        elif r['kind']=='unparsed':r.update(text=r.get('remark'),task=ref)
    return rows

def restock_tool(tools):
    # restock은 12/03에 은퇴했다. 은퇴 전에도 이 계획 조회는 11/25부터 같은 오류로 끝났다.
    try:return tools('restock')
    except FileNotFoundError:raise KeyError('sku') from None

def native_check(args,root,now,get,tools,kit,clock=time.time):
    out={'wake_summary':'','sleep_seconds':120,'next_wake_at':None,'next_call':None,'buy_summary':{'attempted':False,'bought':0,'reason':None,'purchases':[]}}
    out.update({k:[] for k in ('owner_proposals','owner_alerts','rule_changes','rule_replan','learn_candidates')});out['errors']={}
    def call(k,fn):
        try:return fn()
        except Exception as e:out['errors'][k]=type(e).__name__;return None
    sync=call('sync',lambda:tools('trade_book')['run']({'op':'sync'},kit));synced=ok(sync)
    snap=call('snapshot',lambda:tools('market_snapshot')['snapshot'](root,now,get)) or {}
    stock=call('stock',lambda:read_plain(root/'stock.json',{})) or {};balance=snap.get('balance',stock.get('balance'))
    prices=call('pricing',lambda:tools('market_prices')['pricing'](root,now,get,kit.name,kit.shop_url,balance)) or {}
    rows=call('events',lambda:events(root));synced=synced and rows is not None;rows=rows or []
    old=read_plain(root/'market-check-cursor.json',{});last=old.get('last',now-21600)
    recent={k:[r for r in rows if r['kind']==k and (stamp(r.get('ts')) or 0)>=last] for k in ('sale','restock','miss')}
    rates=Counter()
    if synced:
        for r in rows:
            if r['kind']=='sale' and now-21600 <= (stamp(r.get('ts')) or 0)<=now:rates[r.get('sku')]+=r.get('units') or 1
    inventory=[]
    for sku,units in stock.get('units_by_sku',{}).items():
        costs=[u.get('cost',u.get('unit_cost')) for u in units];costs=[c for c in costs if type(c) is int]
        inventory.append(dict(sku=sku,qty=len(units),min_cost=min(costs,default=None),sales_per_hour=rates[sku]/6 if synced else None))
    raw=call('plan',lambda:restock_tool(tools)['run']({'op':'plan','ledger_synced':True},kit)) if synced else None
    valid=ok(raw);p=raw if valid else {}
    official=call('supply',lambda:get('/api/restock')) or {}
    if not isinstance(official,dict):official={}
    w=p.get('supply') or snap.get('supply') or stock.get('supply') or {}
    opens=stamp(official.get('next_opens_at') or official.get('opens_at') or p.get('opens_at') or w.get('next_opens_at') or w.get('opens_at'))
    closes=stamp(official.get('closes_at') or p.get('closes_at') or w.get('closes_at'))
    opened=ok(official) and official.get('open') is True
    rnd=snap.get('round') or read_plain(root/'round.json',{}) or {}
    close=stamp(snap.get('close_at') or rnd.get('closes_at') or os.environ.get('R4_CLOSE_AT'));changes=snap.get('changes') or snap.get('rule_changes') or []
    eligible=synced and valid and p.get('window_closed') is False and opened and (close is None or clock()<close) and (closes is None or clock()<closes)
    if eligible:out['next_call']={'tool':'restock','args':{'op':'buy'}}
    plan=dict(next_call='buy' if eligible else 'check',next_at=now if eligible else opens,items=(p.get('miss_plan') or [])+(p.get('sales_plan') or []),window_closed=not opened)
    ranking=prices.get('ranking') or {};rank=ranking.get('rank_delta',prices.get('rank_delta'))
    gov=call('governance',lambda:tools('market_governance')['governance'](root,now,dict(changes=changes,close_at=close,rank_delta=rank,inventory=inventory,plan=plan,ledger_synced=synced,events=rows))) or {}
    out['rule_changes']=changes
    if not args.get('plan_only'):
        refunds=[v['text'] for v in gov.get('owner_proposals',[]) if v.get('kind')=='warranty_review']
        if refunds:
            with (root.parent/'notes.md').open('a',encoding='utf-8') as f:
                f.write('\n'+'\n'.join(refunds)+'\n')
    for k in ('owner_proposals','owner_alerts','rule_changes','rule_replan','learn_candidates'):
        if k in gov:out[k]=gov[k]
    purchase=None;attempted=False
    if eligible and ((close is not None and clock()>=close) or (closes is not None and clock()>=closes)):
        eligible=False;out['next_call']=None;plan.update(next_call='check',next_at=opens)
    if eligible and not args.get('plan_only'):
        attempted=True;purchase=call('buy',lambda:restock_tool(tools)['run']({'op':'buy'},kit))
    reason=('plan_only' if args.get('plan_only') else 'ledger_unsynced' if not synced else 'plan_unverified' if not valid else 'purchase_unverified' if attempted else 'window_closed' if not opened or p.get('window_closed') is not False else 'deadline_reached')
    summary=out['buy_summary'];summary.update(attempted=attempted,reason=reason)
    if attempted:summary['bought']=None
    if isinstance(purchase,dict):
        summary.update(bought=purchase.get('bought'),reason=purchase.get('reason') or purchase.get('error'),purchases=purchase.get('purchases') or [])
        if isinstance(purchase.get('window_closed'),bool):
            summary['window_closed']=purchase['window_closed']
            if purchase['window_closed']:
                opened=False;out['next_call']=None;opens=stamp(purchase.get('opens_at')) or opens
                plan.update(next_call='check',next_at=opens,window_closed=True)
    budget=call('budget',lambda:read_plain(root/'budget.json',{})) or {};day=(int(clock())+32400)//86400
    if budget.get('warn') and old.get('warn_day')!=day:
        out['owner_alerts'].append('[주인 알림] 모델 예산 경고: '+str(budget['warn'])[:180]);old['warn_day']=day
    status={} if summary.get('window_closed') is True and official.get('open') is True else official
    seconds,wake,why=wake_schedule(status,clock,lambda:call('supply_refresh',lambda:get('/api/restock')))
    bought=summary['bought'];result='미시도' if not attempted else '미확인' if bought is None else str(bought)
    out.update(sleep_seconds=seconds,next_wake_at=wake,wake_summary=f'{seconds}초 후 {wake} 기상 ({why}); 실제 구매: {result}')
    if not args.get('plan_only'):
        old['last']=now if synced else last;save_tmp(root/'market-check-cursor.json',old)
    activity={k:{'count':len(v) if synced or k!='sale' else None,'reasons':dict(Counter(str(r.get('reason') or r.get('remark') or '') for r in v)) if k=='miss' else {},'events':v} for k,v in recent.items()}
    out.update(balance=balance,rank_delta=rank,inventory=inventory,plan=plan,window_closed=not opened,ledger_synced=synced,close_at=close,events=activity,summary=activity,sales=activity['sale'],restocks=activity['restock'],misses=activity['miss'],budget=budget,purchase=purchase,buy_attempted=attempted)
    return out

# ---- 수수료 변경·주인 제안·사전 점검을 원래 점검에 덧붙임
def bridge(native,args,root,now,get,tools,kit,clock):
    extra={}; errors={}; proposals=[]; alerts=[]; observed=False
    def attempt(key,fn):
        try: return fn()
        except Exception as exc: errors[key]=type(exc).__name__; return None
    def wrapped(name):
        module=tools(name)
        if name!='market_governance': return module
        def decorate(fn):
            def invoke(*a,**kw):
                nonlocal observed
                result=fn(*a,**kw)
                if observed or args.get('plan_only'): return result
                observed=True
                facts=kw.get('facts')
                if facts is None:
                    facts=next((x.get('facts',x) for x in a if isinstance(x,dict) and ('facts' in x or 'ledger_synced' in x)),{})
                facts=dict(facts or {})
                if isinstance(result,dict):
                    for key in ('owner_alerts','rule_changes','rule_replan','owner_proposals'):
                        if key in result: facts[key]=result[key]
                facts.setdefault('owner_proposals',[])
                policy=attempt('policy_load',lambda:tools('market_policy_r10'))
                if policy is not None:
                    chain=attempt('policy_chain',lambda:get('/api/chain'))
                    fee=attempt('policy_fees',lambda:policy['fees'](root,now,chain if isinstance(chain,dict) else {}))
                    if fee is not None: extra['fee_status']=fee
                    if isinstance(fee,dict) and fee.get('changed') is True:
                        fmt=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True)
                        alerts.append('[주인 알림] 공식 수수료 변경: '+fmt(fee.get('before'))+' → '+fmt(fee.get('after'))+'; 출처: '+fmt(fee.get('source')))
                    dump=attempt('policy_dumping',lambda:policy['dumping'](root,now,facts))
                    if isinstance(dump,dict): dump=dump.get('owner_proposals',[])
                    if isinstance(dump,list): proposals.extend(dump)
                if facts.get('ledger_synced') is True:
                    lex=attempt('policy_lexicon_cycle',lambda:tools('market_lexicon_cycle')['cycle'](root,now,facts,tools('lexicon_update')['update']))
                    if isinstance(lex,dict):
                        extra.update({k:lex[k] for k in ('disable_candidates','lexicon_disable') if k in lex})
                return result
            return invoke
        return {k:decorate(v) if k in ('run','governance','govern','evaluate') and callable(v) else v for k,v in module.items()}
    out=native(args,root,now,get,wrapped,kit,clock=clock)
    if isinstance(out,dict):
        out.update(extra)
        for key,items in (('owner_proposals',proposals),('owner_alerts',alerts)):
            for item in items:
                if item not in out.setdefault(key,[]): out[key].append(item)
        if errors: out.setdefault('errors',{}).update(errors)
    return out

# ---- 로그인한 재고 요약
def summarize(rows,previous=None):
    bins=defaultdict(list)
    for row in rows:bins[row['sku']].append(row)
    prior={r['sku']:r for r in (previous or []) if isinstance(r,dict) and 'sku' in r}
    inventory=[]
    for sku,units in sorted(bins.items()):
        costs=[u['cost'] for u in units if type(u.get('cost')) is int]
        inventory.append({'sku':sku,'qty':len(units),'min_cost':min(costs,default=None),
                          'sales_per_hour':prior.get(sku,{}).get('sales_per_hour')})
    return {'sellable_units':len(rows),'sellable_skus':len(inventory),
            'food_units':sum(u.get('kind')=='food' for u in rows),
            'inventory_source':'authenticated /api/inventory units','inventory':inventory}

def attach(answer,fetch,now):
    if not isinstance(answer,dict):return answer
    try:
        active=runpy.run_path('tools/forum_post/logic.py')['active']
        snapshot=summarize(active(fetch(),now),answer.get('inventory'))
    except (OSError,ValueError,KeyError,TypeError,httpx.HTTPError):
        snapshot={'sellable_units':None,'sellable_skus':None,'food_units':None,'inventory_error':'live inventory unavailable'}
    inventory=snapshot.pop('inventory',None)
    compact={**snapshot,**{k:v for k,v in answer.items() if k not in snapshot and k!='inventory'}}
    return {**compact,'inventory':inventory}

def check(args,root,now,get,tools,kit,clock=time.time):
    result=bridge(native_check,args,root,now,get,tools,kit,clock)
    return attach(result,lambda:get('/api/inventory'),now)

def focus(args):
    mode=args.get('op')
    return mode in ('stock_focus','supply_candidates') or mode in FOCUSED and 'skus' in args

# ---- 공개 정산 시세 갱신
def read(path,fallback):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return fallback

def save_prices(path,value):
    tmp=path.with_suffix('.r4-price-new')
    tmp.write_text(json.dumps(value,ensure_ascii=False)+'\n')
    tmp.replace(path)

def norm(x):return str(x or '').rstrip('/').casefold()

def at_kst(now):return datetime.fromtimestamp(now,KST).isoformat(timespec='seconds')

def add(rows,window,cursor,aliases,name,url,now):
    mine={norm(name),norm(url),*aliases}-{''}
    tail=[x for x in window if now-FULL<=x[1]<=now]
    for row in rows:
        seq,stamp=row['seq'],row['ts']
        if seq<=cursor:continue
        cursor=seq
        d=row.get('data') or {}
        if row.get('kind')=='join' and norm(d.get('name'))==norm(name) and d.get('role')=='shop' and d.get('url'):
            mine.add(norm(d['url']))
        if row.get('round')!=4 or row.get('kind')!='settle' or not now-FULL<=stamp<=now:continue
        sku,grade,amount=d.get('sku'),d.get('grade'),d.get('amount')
        if isinstance(sku,str) and SKU.fullmatch(sku) and grade in ('A','B','C') and type(amount) is int and amount>0:
            tail.append([seq,stamp,sku,grade,amount,norm(d.get('shop'))])
    return tail,cursor,sorted(mine)

def sample(rows,now):
    recent=[r for r in rows if now-RECENT<=r[0]<=now]
    selected=recent if len(recent)>=MIN else [r for r in rows if now-FULL<=r[0]<=now]
    if not selected:return None
    return {'median_credits':statistics.median(v for _,v in selected),'samples':len(selected),
            'from_ts':min(t for t,_ in selected),'to_ts':max(t for t,_ in selected),
            'window_hours':6 if selected is recent else 24,'source':SOURCE}

def index(window,aliases,catalog,now):
    sku_prices={}; categories={}; competitors={}
    for _,ts,sku,grade,amount,shop in window:
        row=[ts,amount]
        sku_prices.setdefault(sku,{}).setdefault(grade,[]).append(row)
        label=catalog.get(sku)
        if label:categories.setdefault(label,{}).setdefault(grade,[]).append(row)
        if shop and shop not in aliases:competitors.setdefault(f'{sku}:{grade}',[]).append(row)
    def medians(groups):
        return {key:{g:sample(rows,now) for g,rows in gs.items()} for key,gs in groups.items()}
    return medians(sku_prices),medians(categories),competitors

def fetch(client,path,auth=None):
    r=client.get(path,headers=auth);r.raise_for_status();return r.json()

def refresh_prices(kit,now=None):
    now=time.time() if now is None else now
    root=Path('state'); state=root/'price-ledger-window.json'; main=root/'prices.json'
    with (root/'public-prices.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        cached=read(state,{})
        if (type(cached.get('cursor')) is int and 0<=now-cached.get('updated_at',0)<60 and
                read(main,{}).get('updated_at')==cached['updated_at']):
            return cached['summary']
        old=read(main,{})
        catalog=read(root/'catalog_index.json',{}).get('items') or {}
        cats={**old.get('categories',{}),**{sku:x['category'] for sku,x in catalog.items() if isinstance(x,dict) and x.get('category')}}
        prices={**old.get('list_prices',{}),**{sku:x['list_price'] for sku,x in catalog.items() if isinstance(x,dict) and type(x.get('list_price')) is int}}
        cursor=cached.get('cursor')
        window=cached.get('rows',[])
        if type(cursor) is not int or not 0<=now-cached.get('updated_at',0)<=FULL or not isinstance(window,list):
            cursor=None;window=[]
        aliases=read(root/'competitor-prices.json',{}).get('own_aliases',[])
        history=runpy.run_path('tools/supply_ledger/logic.py')['history']
        with httpx.Client(base_url=kit.market,timeout=4,follow_redirects=False,trust_env=False) as client:
            pages=list(history(lambda p:fetch(client,p),now-FULL,cursor))
        if not pages or not pages[-1][2]:raise ValueError('incomplete market price ledger')
        rows,new_cursor,aliases=add((r for batch,_,_ in pages for r in batch),window,cursor or 0,
                                    aliases,kit.name,kit.shop_url,now)
        new_cursor=max(new_cursor,pages[-1][1] or 0)
        values,by_category,pairs=index(rows,set(aliases),cats,now)
        summary={'prices_updated_at':int(now),'prices_updated_kst':at_kst(now),
                 'prices_sku_count':len(values),'prices_category_count':len(by_category),
                 'settlement_samples':len(rows),'ledger_cursor':new_cursor}
        save_prices(root/'competitor-prices.json',{'ts':now,'pairs':pairs,'own_aliases':aliases})
        save_prices(main,{'values':values,'by_category':by_category,'categories':cats,'list_prices':prices,'updated_at':now})
        save_prices(state,{'cursor':new_cursor,'updated_at':now,'rows':rows,'summary':summary})
        return summary

def price_book(raw):
    return {target:{f'{key}:{g}':{'median':v['median_credits'],'samples':v['samples']}
                    for key,gs in raw.get(source,{}).items() for g,v in gs.items() if v}
            for target,source in (('sku','values'),('category','by_category'))}

def numbers(rows,fees,book,quote,now):
    out=[]
    for u in rows:
        try:
            q=quote({**u,'food':u.get('kind')=='food'},book,{**fees,'now':now},None,True)
            price=q['price'] if q.get('grade_eligible',True) and q['price']<=u['list_price'] else None
            out.append({'sku':u['sku'],'grade':u['grade'],'price':price,'floor':q['floor'],
                        'reference':q.get('reference'),'bid':q.get('owner_requested'),
                        'samples':q.get('competitor_samples'),'window_hours':q.get('market_window_hours')})
        except (KeyError,ValueError,TypeError):continue
    return out

def proof(kit,op,now=None):
    now=time.time() if now is None else now
    root=Path('state'); path=root/'price-rollout-proof.json'
    head=read(root/'prices.json',{})
    quote=runpy.run_path('tools/shop_quote/logic.py')['price']
    if op=='price_rollout':
        old=read(path,{})
        if not old.get('products'):return {'price_proof':'no_baseline'}
        result=numbers(old['products'],old['fees'],price_book(head),quote,now)
        save_prices(path,{**old,'after':result,'after_at':int(now)})
        return {'price_proof':'same_authenticated_units','priced_groups':len(result)}
    auth={'Authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(base_url=kit.market,timeout=5,follow_redirects=False,trust_env=False) as client:
        units=fetch(client,'/api/inventory',auth)['units']
        chain=fetch(client,'/api/chain')
    few={}
    for u in sorted(units,key=lambda x:x.get('cost',0)):
        if (u.get('sku') in FOCUS and u.get('status','stock')=='stock' and u.get('grade') in ('A','B','C')
                and (u.get('expires_at') or now)>now+3600):
            few.setdefault((u['sku'],u['grade']),{k:u.get(k) for k in ('sku','grade','kind','cost','list_price','expires_at','category')})
    fees={'market_fee_bps':int(chain['market_fee_bps']),'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
    rows=list(few.values())
    save_prices(path,{'products':rows,'fees':fees,'before_at':int(now),'before':numbers(rows,fees,price_book(head),quote,now)})
    return {'price_baseline_at':int(now),'priced_groups':len(rows)}

# ---- 미확정 송금 대조와 SKU별 수량
def save_reconcile(path,value):
    tmp=path.with_suffix('.reconcile-tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False)+'\n');tmp.replace(path)

def digest(x):return x.lower() if isinstance(x,str) and TX.fullmatch(x) else None

def collect(rows,known,shop):
    txs=dict(known); units={}
    for row in rows:
        d=row.get('data') or {}; tx=digest(d.get('tx_hash')); qty=d.get('qty')
        if row.get('kind')!='supply' or d.get('shop')!=shop or not tx or type(qty) is not int or qty<1:continue
        txs[tx]={'qty':qty,'sku':d.get('sku'),'ts':row['ts']}
        ids=d.get('units',[])
        if (isinstance(ids,list) and len(ids)==qty and all(isinstance(k,str) and k for k in ids) and len(set(ids))==qty):
            units.update({k:{'qty':qty,'credits':(205+qty-1)//qty,'source':'public_supply_batch'} for k in ids})
    return txs,units

def reconcile(nonces,supply,other,journals):
    seen=set(supply)|set(other)
    latest,pending=nonces
    open_rows=[r for r in journals if digest(r.get('tx_hash')) not in supply]
    return {'미확정_건수':max(0,pending-len(seen),len(open_rows)),
            'nonce_latest':latest,'nonce_pending':pending,'supply_tx_count':len(supply),
            'known_other_tx_count':len(other),'journal_pending_count':len(open_rows),
            'nonce_gap':max(0,pending-len(seen))}

def market_get(c,path,auth=None):
    r=c.get(path,headers=auth);r.raise_for_status();return r.json()

def chain_rpc(c,method,*params):
    r=c.post(RPC,json={'jsonrpc':'2.0','id':1,'method':method,'params':params})
    r.raise_for_status()
    return r.json()['result']

def snapshot(kit,root,c,net,now):
    p=root/'supply-reconciliation.json'
    with (root/'supply-reconciliation.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        cache=read(p,{})
        if 0<=now-cache.get('checked_at',0)<45 and 'summary' in cache:return cache['summary']
        ledger=runpy.run_path('tools/supply_ledger/logic.py')['history']
        pages=list(ledger(lambda path:market_get(c,path),0,cache.get('cursor',0)))
        if not pages or not pages[-1][2]:raise ValueError('incomplete public supply ledger')
        txs,new_units=collect((r for page,_,_ in pages for r in page),cache.get('transactions',{}),kit.name)
        address=kit.address('shop')
        nonces=[int(chain_rpc(net,'eth_getTransactionCount',address,x),16) for x in ('latest','pending')]
        other=set()
        for record in read(root/'refund-journal.json',{}).values():
            if not isinstance(record,dict):continue
            tx=digest(record.get('tx_hash'))
            if record.get('status')!='paid' or not tx:continue
            chain=chain_rpc(net,'eth_getTransactionByHash',tx)
            if isinstance(chain,dict) and str(chain.get('from','')).casefold()==address.casefold() and chain.get('blockNumber'):
                other.add(tx)
        paths=[root/'supply-payment.json',*(root/'home-pay').glob('*/supply-payment.json')]
        journals=[read(path,{}) for path in paths if path.is_file()]
        summary={**reconcile(nonces,txs,other,journals),'reconciled_at':int(now)}
        # Leave the existing idempotent payment journal to the approved executor.
        gas=root/'supply-gas-units.json'
        data=read(gas,{})
        if new_units:save_reconcile(gas,{**data,**new_units})
        save_reconcile(p,{'cursor':pages[-1][1] or 0,'checked_at':now,'transactions':txs,'summary':summary})
        return summary

def qty_map(rows,skus,now):
    counts=Counter(x['sku'] for x in rows if isinstance(x,dict) and x.get('sku') and x.get('status','stock')=='stock'
                   and (x.get('expires_at') is None or x['expires_at']>now))
    choices=list(dict.fromkeys(skus or sorted(counts)))[:20]
    return {'qty':{s:counts[s] for s in choices},'sku_count':len(counts),'units':sum(counts.values()),
            'more_skus':max(0,len(counts)-len(choices))}

def bounded_plan(window,counts,owner):
    q=counts['qty']
    return {'next_at':window.get('opens_at'),'open':bool(window.get('open')),'op':'plan',
            'owner_needs':{r['sku']:max(0,r['qty']-q.get(r['sku'],0)) for r in owner
                           if isinstance(r,dict) and r.get('sku') in q and type(r.get('qty')) is int}}

def stock_summary(out):
    if not isinstance(out,dict) or type(out.get('units')) is not int:return out
    return {**out,'sellable_units':out['units'],'sellable_skus':out['sku_count'],
            'inventory_source':'authenticated /api/inventory units'}

# ---- 실행 경로: 안쪽(원래 점검)부터 바깥(요약) 순서
def run_native(args,kit,restock=None):
    root=Path('state');root.mkdir(exist_ok=True)
    cache={}
    def tools(name):
        if name not in cache:cache[name]=restock if name=='restock' and restock else runpy.run_path(str(Path('tools')/name/'logic.py'))
        return cache[name]
    with httpx.Client(base_url=kit.market,timeout=10) as c:
        def get(path,**kwargs):
            if not isinstance(path,str) or not path.startswith('/') or path.startswith('//'):raise ValueError('relative market path required')
            headers=dict(kwargs.pop('headers',{}) or {})
            headers.setdefault('authorization','Bearer '+kit.token('shop'))
            r=c.get(path,headers=headers,**kwargs);r.raise_for_status()
            data=r.json()
            if path=='/api/inventory' and data.get('balance') is None:
                data=dict(data,balance=tools('market_coin')['cash'](data,get,c.post,kit.address('shop')))
            return data
        return bridge(native_check,args,root,int(time.time()),get,tools,kit,time.time)

def run_inventory(args,kit,restock=None):
    mode=args.get('op')
    result={} if mode in ('inventory','stock','sellable_stock') else run_native(args,kit,restock)
    def fetch():
        with httpx.Client(base_url=kit.market,timeout=5,follow_redirects=False,trust_env=False) as c:
            reply=c.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')})
            reply.raise_for_status()
            return reply.json()
    return attach(result,fetch,time.time())

def run_focus(args,kit,restock=None):
    if focus(args):
        return runpy.run_path('tools/supply_candidates/logic.py')['run'](args,kit)
    return run_inventory(args,kit,restock)

def run_prices(args,kit,restock=None):
    op=args.get('op')
    if op=='price_baseline':return proof(kit,op)
    result={} if op=='refresh_prices' else run_focus(args,kit,restock)
    try:meta=refresh_prices(kit)
    except (OSError,ValueError,KeyError,TypeError,httpx.HTTPError) as error:
        stamp=read(Path('state/prices.json'),{}).get('updated_at')
        meta={'prices_updated_at':int(stamp) if stamp else None,'prices_refresh_error':type(error).__name__}
        if op=='refresh_prices':meta['error']='public_price_refresh_failed'
    return {**result,**meta} if isinstance(result,dict) else {'check':result,**meta}

def run_reconcile(args,kit,restock=None):
    mode=args.get('op')
    if mode in ('price_baseline','price_rollout','refresh_prices'):return run_prices(args,kit,restock)
    root=Path('state');now=time.time()
    with httpx.Client(base_url=kit.market,timeout=5,trust_env=False,follow_redirects=False) as c,httpx.Client(timeout=5,trust_env=False,follow_redirects=False) as net:
        try:summary=snapshot(kit,root,c,net,now)
        except (OSError,ValueError,TypeError,KeyError,httpx.HTTPError):
            summary={'미확정_건수':None,'reconciliation_error':'source_unavailable'}
        if mode=='reconcile':return summary
        owner=read(root/'owner-buy-list.json',[])
        focus=args.get('skus') or [r['sku'] for r in owner if isinstance(r,dict) and 'sku' in r]
        inv=market_get(c,'/api/inventory',{'Authorization':'Bearer '+kit.token('shop')})
        compact=qty_map(inv['units'],focus,now)
        w=market_get(c,'/api/restock')
    if mode in ('inventory','stock','sellable_stock','stock_focus','supply_candidates','plan'):
        return {**summary,**compact,'plan':bounded_plan(w,compact,owner)}
    try:old=run_prices({**args,'plan_only':True},kit,restock)
    except KeyError:old={'legacy_check_error':'KeyError'}
    extra={k:v for k,v in old.items() if k not in ('inventory','plan','plan_error','error')} if isinstance(old,dict) else {}
    out={**summary,**extra,**compact,'plan':bounded_plan(w,compact,owner)}
    if isinstance(old,dict) and old.get('error'):out['legacy_check_error']=type(old['error']).__name__
    return out

def run_summary(args,kit,restock=None):
    out=run_reconcile(args,kit,restock)
    if isinstance(out,dict) and type(out.get('units')) is int:
        out.pop('inventory_error',None)
    return stock_summary(out)

def run(args,kit):
    if args.get('op') in ('refresh_prices','price_baseline','price_rollout','reconcile','plan','stock',
                          'inventory','sellable_stock','stock_focus','supply_candidates'):
        return run_summary(args,kit)
    def plan(args,kit):
        if args.get('op')!='plan':return {'error':'read-only market check plan'}
        with httpx.Client(base_url=kit.market,timeout=5,trust_env=False,follow_redirects=False) as c:
            def get(path):
                r=c.get(path,headers={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None)
                r.raise_for_status()
                return r.json()
            return projected_plan(Path('state'),get)
    # 이 경로의 입고 계획은 주인 목록과 현재 재고만으로 세운다(restock 도구를 부르지 않는다).
    result=run_summary({**args,'op':'check' if args.get('op')=='plan_verify' else args.get('op'),'plan_only':True},kit,{'run':plan})
    if args.get('op')=='plan_verify' and isinstance(result,dict):
        return {'plan_error':(result.get('errors') or {}).get('plan'),'nonce':result.get('nonce_latest'),
                'sellable_units':result.get('sellable_units'),'plan':result.get('plan')}
    return result
