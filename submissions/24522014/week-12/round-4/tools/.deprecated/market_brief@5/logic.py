import httpx
import time
import json
import os

def _num(v):
    try:
        return float(v)
    except Exception:
        return None

def _age(p,k,now,a,kit,n):
    if kit.testing and n in a: return now-float(a[n])
    try:
        with open(p,encoding='utf-8') as f: return now-float(json.load(f).get(k,0) or 0)
    except Exception: return 1e9

def _mt(p,now,a,kit,n):
    if kit.testing and n in a: return now-float(a[n])
    try: return now-os.path.getmtime(p)
    except Exception: return 1e9

def _todo(now,rs,a,kit):
    t=['restock_batch 먼저(재입고 열림)'] if rs['open_now'] else []
    p=_age('forum_last.json','last_time',now,a,kit,'test_last')
    if p>=300: t.append('forum_post 한 번(마지막 글 %d분 전)'%(p//60))
    r=_age('review.json','time',now,a,kit,'test_review')
    if r>=3600 and not rs['open_now']: t.append('market_review 한 번(마지막 분석 %d분 전)'%(r//60))
    m=_mt('improve_log.json',now,a,kit,'test_improve')
    if m>=10800 and not rs['open_now']: t.append("improve_log 판정 한 번(마지막 기록 %d시간 전. 5단계 나: 판정할 숫자가 없으면 '판정 불가, 값은 그대로'로 닫고 다: 새 실험 하나)"%(m//3600))
    q=_mt('sales_prices_at.json',now,a,kit,'test_prices_at')
    if q>=3600 and not rs['open_now']: t.append('sales_ledger 한 번(값 기준 sales_prices.json이 %d분 전. 처음 값은 최근 6시간 판매가 중간값에서 나온다)'%(q//60))
    if os.path.exists('tools/our_sales/forge.json'): t.append('our_sales 한 번(지난번 뒤 판매와 이익)')
    return t

def run(args, kit):
    base=kit.market
    h={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(base+'/api/inventory',headers=h,timeout=10).json()
    rest=httpx.get(base+'/api/restock',timeout=10).json()
    src=rest if isinstance(rest,dict) else {}
    if isinstance(inv,dict) and isinstance(inv.get('restock'),dict) and 'opens_at' in inv['restock']:
        src=inv['restock']
    o=_num(src.get('opens_at'))
    c=_num(src.get('closes_at'))
    now=time.time()
    if o is None or c is None:
        restock={'open_now':False,'seconds_left':0,'sleep_seconds':300}
    else:
        open_now=o<=now<=c
        restock={'open_now':open_now,'seconds_left':int(c-now) if open_now else 0,'sleep_seconds':0 if open_now else max(30,min(300,int(o+3-now)))}
    stock={}
    units=inv.get('units') if isinstance(inv,dict) else inv
    if isinstance(units,list):
        for u in units:
            if isinstance(u,dict):
                s=u.get('sku') or u.get('name') or '?'
                stock[s]=stock.get(s,0)+1
    result={'todo':_todo(now,restock,args,kit),'restock':restock,'stock':stock,'inventory':inv,'restock_raw':rest}
    for path,key in [('/api/balance','balance'),('/api/wallet','wallet')]:
        try:
            r=httpx.get(base+path,headers=h,timeout=10)
            if r.status_code<300:
                result[key]=r.json()
                break
        except Exception:
            pass
    if isinstance(inv,dict):
        for k in ('balance','credits','wallet_balance'):
            if k in inv:
                result['balance']=inv[k]
                break
    return result
