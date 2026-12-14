import runpy
import json,re,time
from pathlib import Path

import httpx

SKU=re.compile(r'G[0-9a-f]{8}',re.I)
FIELDS=('unit','sku','name','kind','grade','status','cost','category','list_price','expires_at','supplied_at')

def read(path,fallback):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return fallback

def save(path,value):
    temp=path.with_suffix('.metrics-new')
    temp.write_text(json.dumps(value,ensure_ascii=False)+'\n')
    temp.replace(path)

def stock_rows(data,now):
    groups={};seen=set()
    for u in data['units']:
        uid=u.get('unit');sku=u.get('sku');e=u.get('expires_at')
        if not uid or uid in seen or not SKU.fullmatch(str(sku or '')) or u.get('status','stock')!='stock':continue
        if u.get('kind')=='food' and (type(e) not in (int,float) or e<=now):continue
        if u.get('grade') not in ('A','B','C'):continue
        groups.setdefault(sku,[]).append({key:u[key] for key in FIELDS if key in u})
        seen.add(uid)
    return {'observed_at':now,'source':'authenticated_inventory','balance':data.get('balance'),
            'supply':data.get('restock'),'units_by_sku':groups}

def observe_157_certificates(inventory, snapshot):
    # Keep only the market's actual matching certificate fields required by the 158 reader.
    current={row['unit']:row for batch in snapshot['units_by_sku'].values() for row in batch}
    verified={}
    duplicated=set()
    observed_fields=('unit','sku','grade','cost','expires_at')
    for row in inventory['units']:
        uid=row.get('unit')
        if not isinstance(uid,str) or uid not in current or row.get('grade') not in ('A','B'):
            continue
        if uid in verified:
            duplicated.add(uid)
        cert=row.get('cert')
        fields=cert.get('cert') if isinstance(cert,dict) else None
        signature=cert.get('sig') if isinstance(cert,dict) else None
        if (not isinstance(fields,dict) or not signature
                or any(fields.get(k)!=row.get(k) for k in ('unit','sku'))
                or fields.get('grade') not in (None,row['grade'])
                or any(row.get(k)!=current[uid].get(k) for k in observed_fields)):
            duplicated.add(uid)
            continue
        verified[uid]={'facts':{k:row.get(k) for k in observed_fields},
                       'cert':{'cert':{k:fields[k] for k in ('unit','sku','grade') if k in fields}}}
    return {'observed_at':snapshot['observed_at'],'source':'market_stock_metrics:authenticated_inventory',
            'units':{uid:doc for uid,doc in verified.items() if uid not in duplicated}}


def sold_index(fetch,previous,now):
    fetch=sealed()['ledger_get'](fetch,Path('state'))
    cursor=previous.get('cursor',0)
    skus=set(previous.get('skus',[]))
    for _ in range(24):
        rows=fetch('/api/ledger?after='+str(cursor))
        if not isinstance(rows,list) or len(rows)>500:raise ValueError('invalid ledger page')
        for row in rows:
            seq=row['seq']
            if type(seq) is not int or seq<=cursor:raise ValueError('nonadvancing ledger cursor')
            cursor=seq
            data=row['data'];sku=str(data.get('sku') or '')
            if row['kind']=='settle' and row['round']==4 and SKU.fullmatch(sku):skus.add(sku)
        if len(rows)<500:return {'cursor':cursor,'skus':sorted(skus),'tail':True,'observed_at':now}
    raise ValueError('ledger tail unavailable')

def run(args,kit):
    root=Path('state');now=int(time.time())
    with httpx.Client(base_url=kit.market,timeout=4,follow_redirects=False,trust_env=False) as c:
        def get(path):
            auth={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
            r=c.get(path,headers=auth);r.raise_for_status();return r.json()
        inventory=get('/api/inventory')
        value=stock_rows(inventory,now)
        save(root/'stock.json',value)
        try:
            save(root/'price-null-157-certificates.json',observe_157_certificates(inventory,value))
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            pass
        path=root/'market-sold-skus.json'; prior=read(path,{})
        refresh=now-prior.get('observed_at',0)>=300
        if refresh:save(path,sold_index(get,prior,now))
    return {'inventory_units':sum(map(len,value['units_by_sku'].values())),
            'sold_index_refreshed':refresh,'observed_at':now}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
