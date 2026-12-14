import math, json, re, runpy, time
from pathlib import Path
from urllib.parse import urlsplit
import httpx

def matches(text):
    return isinstance(text,str) and not re.search(r'할인|깎아',text) and bool(re.search(r'전체\s*(?:재고\s*)?목록|모든\s*(?:상품|품목|SKU)|어떤\s*SKU(?:들)?[^\n]*목록|판매\s*가능\s*재고\s*목록',text,re.I))

def book_of(raw):
    book={'sku':{},'category':{}}
    for dest,src in [('sku','values'),('category','by_category')]:
        for key,grades in raw.get(src,{}).items():
            for grade,entry in grades.items():
                if isinstance(entry,dict) and 'median_credits' in entry:
                    book[dest][f'{key}:{grade}']=dict(entry,median=entry['median_credits'])
    return book

def positive(value):
    return type(value) is int and value>0

def rows(units,book,now,quote,stamp):
    seen=set(); candidates=[]; bmin={}; groups={}
    for u in units:
        if not isinstance(u,dict): continue
        uid,sku,g,cost,cap=(u.get(k) for k in ('unit','sku','grade','cost','list_price'))
        if not isinstance(uid,str) or not uid or uid in seen or not isinstance(sku,str) or not sku or g not in ('A','B','C') or not positive(cost) or not positive(cap): continue
        c=u.get('cert'); body=c.get('cert') if isinstance(c,dict) else None
        if not isinstance(body,dict) or body.get('unit')!=uid or not isinstance(c.get('sig'),str) or not c['sig'].strip(): continue
        food=u.get('kind')=='food' or u.get('food') is True or u.get('is_food') is True
        expiry=u.get('expires_at'); left=None
        if food or expiry is not None:
            try: e=stamp(expiry)
            except (ValueError,TypeError,OverflowError,OSError): continue
            if type(e) not in (int,float) or not math.isfinite(e) or e<=now: continue
            left=int(e-now)
        category=u.get('category') or u.get('kind') or ''
        unit=dict(u,category=category,food=food)
        parsed={'sku':sku,'category':category,'grade':g,'qty':1,'quantity':1,'agent_trade':False}
        q=quote(unit,book,parsed,None,agent_trade=False)
        floor=max(cost,q['floor']); price=min(cap,q['price'])
        if price<floor: continue
        seen.add(uid); candidates.append((sku,str(u.get('name') or sku),g,price,floor,left))
        if g=='B': bmin[sku]=min(price,bmin.get(sku,price))
    for sku,name,g,price,floor,left in candidates:
        if g=='C': price=min(price,bmin.get(sku,price))
        if price<floor: continue
        key=(sku,g,price)
        row=groups.setdefault(key,dict(sku=sku,name=name,grade=g,qty=0,price=price,remaining_seconds=None))
        row['qty']+=1; old=row['remaining_seconds']
        if left is not None and (old is None or left<old): row['remaining_seconds']=left
    return [groups[k] for k in sorted(groups)]

def render(inventory,page):
    pages=[[]]; size=0
    for r in inventory:
        s=r['remaining_seconds']
        remain='기한 정보 없음' if s is None else (f'{s//86400}일 {s//3600%24}시간' if s>=86400 else f'{s//3600}시간 {s//60%60}분')
        sku=' '.join(r['sku'].split())[:256]; name=' '.join(r['name'].split())[:800]
        line=f"{sku} · {name} · {r['grade']}등급 · {r['qty']}개 · {r['price']} 크레딧 · {remain}"[:1500]
        if size+len(line)+1>1550: pages.append([]); size=0
        pages[-1].append(line); size+=len(line)+1
    page=min(page,len(pages)) if positive(page) else 1
    next_page=page+1 if page<len(pages) else None
    text=f'판매 가능 재고 목록 ({page}/{len(pages)}쪽)\n'+('\n'.join(pages[page-1]) or '판매 가능한 재고가 없습니다.')
    if next_page: text+=f'\n다음 목록: {next_page}쪽'
    return {'reply':text,'state':'completed','data':{'inventory':inventory,'page':page,'next_page':next_page}}

def run(args,kit):
    if not matches(args.get('text')): return {'defer':True}
    try:
        url=kit.market.rstrip('/')+'/api/inventory'; target=urlsplit(url)
        if target.scheme not in ('http','https') or target.hostname!='market.ourolabs.ai' or target.username is not None: raise ValueError('market host')
        helper=runpy.run_path(str(Path('tools')/'shop_quote'/'logic.py'))
        resp=httpx.get(url,headers={'Authorization':'Bearer '+kit.token('shop')},timeout=8,follow_redirects=False)
        resp.raise_for_status(); units=resp.json()['units']
        if not isinstance(units,list): raise ValueError('units')
        try: book=book_of(json.loads(Path('state/prices.json').read_text(encoding='utf-8')))
        except FileNotFoundError: book=book_of({})
        listing=rows(units,book,time.time(),helper['price'],helper['stamp']); page=args.get('page',1)
        return render(listing,page)
    except Exception:
        return {'reply':'재고를 확인하지 못했습니다','state':'completed'}
