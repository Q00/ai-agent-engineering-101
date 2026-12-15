import ast,json,math,os,re,time
from datetime import datetime,timezone,timedelta
import httpx
KST=timezone(timedelta(hours=9))
CORE='data/merchant_core.py'
TAG='# UNIT_CLEARANCE_V1'
RULE=re.compile(r'(?m)^        # UNIT_CLEARANCE_V1\n        if \(u\.get\("unit"\),sku,ug,u\.get\("expires_at"\)\) == (\([^\n]+\)) and 0<left<=24\*3600:\n            p=min\(p,([0-9]+)\)$')
def caps():
    result={}
    for path in ('data/merchant_v59.py',CORE):
        try:
            with open(path,encoding='utf-8') as f: tree=ast.parse(f.read())
        except (OSError,SyntaxError): continue
        for n in tree.body:
            if not isinstance(n,ast.Assign): continue
            for t in n.targets:
                if not isinstance(t,ast.Name) or t.id not in ('CAP','GRADE_CAP'): continue
                try: d=ast.literal_eval(n.value)
                except (ValueError,SyntaxError,TypeError): continue
                if not isinstance(d,dict): continue
                for k,v in d.items():
                    if type(v) is not int or v<=0: continue
                    if t.id=='GRADE_CAP' and isinstance(k,tuple) and len(k)==2: result[str(k[0]).lower()+'|'+str(k[1]).upper()]=v
                    elif t.id=='CAP' and isinstance(k,str): result[k.lower()]=v
    return result

def unit_rules(src):
    hits=RULE.findall(src)
    if src.count(TAG)!=len(hits): raise ValueError('unrecognized unit clearance configuration')
    result={}; seen=set()
    for raw,p in hits:
        k=ast.literal_eval(raw); p=int(p)
        if not isinstance(k,tuple) or len(k)!=4 or not all(isinstance(s,str) and s for s in k[:3]) or type(k[3]) not in (int,float) or not math.isfinite(k[3]) or p-p//100-250<=0: raise ValueError('invalid unit clearance configuration')
        if k[0] in seen: raise ValueError('duplicate clearance unit')
        seen.add(k[0]); result[k]=p
    return result

def expiry(v):
    if v is None: return None
    try: e=float(v)
    except (ValueError,TypeError):
        d=datetime.fromisoformat(str(v).replace('Z','+00:00')); e=(d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    if not math.isfinite(e): raise ValueError('invalid expiry')
    return e/1000 if e>1e11 else e

def unpack(body,totals=()):
    if isinstance(body,dict):
        totals=totals+tuple(body[k] for k in ('total_count','item_count') if k in body)
        for k in ('units','items','inventory','stock','products','data','body'):
            if isinstance(body.get(k),(list,dict)): return unpack(body[k],totals)
        raise ValueError('unit list missing')
    if not isinstance(body,list): raise ValueError('unexpected inventory schema')
    if any(type(t) is not int or t!=len(body) for t in totals): raise ValueError('inventory count mismatch')
    result={}
    for u in body:
        if not isinstance(u,dict): raise ValueError('invalid unit')
        uid=str(u.get('unit') or u.get('unit_id') or ''); sku=str(u.get('sku') or ''); raw_g=str(u.get('grade') or ''); g=raw_g.upper(); raw_e=u.get('expires_at')
        if not uid or not sku or not g or uid in result: raise ValueError('missing or duplicate unit identity')
        result[uid]=(sku,g,str(u.get('name') or u.get('product_name') or sku),int(u.get('list_price') or 0),expiry(u.get('expires_at',u.get('expiry'))),raw_g,raw_e)
    return result

def run(args,kit):
    args=args or {}; prices=args.get('_caps',{}) if kit.testing else caps()
    if args.get('caps_only'): return {'ok':True,'cap':{k:v for k,v in prices.items() if '|' not in k},'grade_cap':{k:v for k,v in prices.items() if '|' in k}}
    try:
        if kit.testing:
            a,b=map(unpack,args['_snapshots']); rules=unit_rules(args.get('_core','')); now=args.get('_now',time.time())
        else:
            with open(CORE,encoding='utf-8') as f: rules=unit_rules(f.read())
            h={'authorization':'Bearer '+kit.token('shop')}; url=kit.market.rstrip('/')+'/api/inventory'
            with httpx.Client(timeout=8) as c:
                def get():
                    r=c.get(url,headers=h); r.raise_for_status(); return unpack(r.json())
                a,b=get(),get()
                if a!=b: a,b=b,get()
            now=time.time()
        if a!=b: raise ValueError('inventory changed during verification')
        groups={}
        for uid,(sku,g,name,lp,e,raw_g,raw_e) in b.items():
            if e is not None and e<=now: continue
            p=prices.get(sku.lower()+'|'+g,prices.get(sku.lower())); p=min(p,lp) if p and lp>0 else p
            special=False
            rule=rules.get((uid,sku.lower(),raw_g,raw_e)) if type(raw_e) in (int,float) else None
            if rule and e is not None and 0<e-now<=86400 and lp>0:
                offer=min(p or lp,rule); special=offer<(p or lp); p=offer
            x=groups.setdefault((sku,g,p,special),{'sku':sku,'grade':g,'name':name,'price':p,'qty':0,'min_expiry':None}); x['qty']+=1
            if special: x['unit_clearance']=True
            if e is not None: x['min_expiry']=e if x['min_expiry'] is None else min(e,x['min_expiry'])
        items=sorted(groups.values(),key=lambda x:(x['min_expiry'] if x['min_expiry'] is not None else float('inf'),x['sku'],x['grade']))
        def line(x):
            p=f"{x['price']:,}크레딧" if x['price'] else '가격 문의'
            e=('소비기한 ' if x.get('unit_clearance') else '가장 이른 소비기한 ')+datetime.fromtimestamp(x['min_expiry'],KST).strftime('%m/%d %H:%M KST') if x['min_expiry'] is not None else '기한 없음'
            tag=' [임박 단위 특가]' if x.get('unit_clearance') else ''
            return f"{x['name']} | 인증 등급: {x['grade']} | {x['qty']}개{tag} · {p} · {e}"
        text='다리아상회입니다. 아래 인증 등급은 공식 재고 기준이며, 상품명에 포함된 상등급·1+등급란과 별개입니다. 재고는 수시로 바뀌며, 구매 요청 시 확인 후 서명 결제서를 발급합니다.\n'+'\n'.join(map(line,items))
        write=not kit.testing and not args.get('dry_run')
        if write:
            try:
                with open('card.json',encoding='utf-8') as f: card=json.load(f)
            except FileNotFoundError: card={}
            card.setdefault('name','다리아상회 (dariaklt)'); card['description']=text
            with open('card.json.sync.tmp','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
            os.replace('card.json.sync.tmp','card.json')
        return {'ok':True,'units':sum(x['qty'] for x in items),'verified_units':len(b),'items':items,'written':write,'description':text}
    except (ValueError,TypeError,KeyError,OverflowError,SyntaxError,OSError,httpx.HTTPError) as e: return {'ok':False,'error':str(e)[:180],'written':False}
