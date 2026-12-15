import ast,json,os,time
from datetime import datetime,timezone,timedelta
import httpx

FILES=('data/merchant_v59.py','data/merchant_core.py')

def caps():
    result={}
    for path in FILES:
        try:
            with open(path,encoding='utf-8') as f: tree=ast.parse(f.read())
        except (OSError,SyntaxError): continue
        for n in tree.body:
            if not isinstance(n,ast.Assign): continue
            for t in n.targets:
                if not isinstance(t,ast.Name) or t.id not in ('CAP','GRADE_CAP'): continue
                try: d=ast.literal_eval(n.value)
                except (ValueError,TypeError,SyntaxError): continue
                if not isinstance(d,dict): continue
                for k,v in d.items():
                    if type(v) is not int or v<=0: continue
                    if t.id=='GRADE_CAP' and isinstance(k,tuple) and len(k)==2: result[str(k[0]).lower()+'|'+str(k[1]).upper()]=v
                    elif t.id=='CAP' and isinstance(k,str): result[k.lower()]=v
    return result

def unpack(body):
    if not isinstance(body,dict): raise ValueError('invalid inventory body')
    total=body.get('total_count',body.get('item_count'))
    rows=next((body[k] for k in ('items','units','inventory','stock') if isinstance(body.get(k),list)),None)
    if type(total) is not int or total<0 or rows is None: raise ValueError('missing total or units')
    if any(not isinstance(u,dict) or not (u.get('unit') or u.get('unit_id')) or not u.get('sku') for u in rows): raise ValueError('invalid unit row')
    return total,rows

def collect(get):
    def key(u): return str(u.get('unit') or u.get('unit_id'))
    for size in (30,14,10,50):
        seen={}; first=None; expected=None
        for page in range(30):
            total,rows=unpack(get(page,size))
            if expected is None: expected=total; first=rows
            if total!=expected or (not rows and len(seen)!=total): break
            keys=[key(u) for u in rows]
            if len(keys)!=len(set(keys)) or any(k in seen for k in keys): break
            seen.update(zip(keys,rows))
            if len(seen)>total: break
            if len(seen)==total:
                if page and unpack(get(0,size))!=(total,first): break
                return list(seen.values())
    raise ValueError('inventory incomplete or changed during pagination')

def run(args,kit):
    args=args or {}; prices=caps()
    if args.get('caps_only'): return {'ok':True,'cap':{k:v for k,v in prices.items() if '|' not in k},'grade_cap':{k:v for k,v in prices.items() if '|' in k}}
    try:
        if kit.testing:
            if '_pages' not in args: return {'ok':False,'error':'fixture required'}
            units=collect(lambda p,s: args['_pages'].get(f'{s}:{p}',args['_pages'].get(f'*:{p}',{'items':[],'total_count':999})))
        else:
            with httpx.Client(timeout=6) as client:
                def get(p,s):
                    r=client.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},params={'page':p,'page_size':s}); r.raise_for_status(); return r.json()
                units=collect(get)
        now=time.time(); groups={}
        for u in units:
            sku=str(u['sku']); grade=str(u.get('grade') or '').upper()
            if not grade: raise ValueError('missing unit grade')
            exp=u.get('expires_at',u.get('expiry')); exp=None if exp is None else float(exp)
            if exp is not None and exp>1e11: exp/=1000
            if exp is not None and exp<=now: continue
            p=prices.get(sku.lower()+'|'+grade,prices.get(sku.lower())); lp=int(u.get('list_price') or 0)
            if p and lp: p=min(p,lp)
            key=(sku,grade,p)
            a=groups.setdefault(key,{'sku':sku,'grade':grade,'price':p,'name':str(u.get('name') or u.get('product_name') or sku),'qty':0,'min_expiry':None})
            a['qty']+=1
            if exp is not None: a['min_expiry']=exp if a['min_expiry'] is None else min(a['min_expiry'],exp)
        items=sorted(groups.values(),key=lambda a:(a['min_expiry'] if a['min_expiry'] is not None else float('inf'),a['sku'],a['grade']))
        def line(a):
            exp='기한 없음' if a['min_expiry'] is None else '가장 이른 소비기한 '+datetime.fromtimestamp(a['min_expiry'],timezone(timedelta(hours=9))).strftime('%m/%d %H:%M KST')
            price=f"{a['price']:,}크레딧" if a['price'] else '가격 문의'
            return f"{a['name']} {a['grade']}등급 {a['qty']}개 · {price} · {exp}"
        desc='다리아상회입니다. 구매 전 실제 상품·등급·가격·소비기한을 확인하고, 원하실 때 서명 결제서를 발급합니다. 재고는 수시로 바뀝니다.\n'+'\n'.join(map(line,items)) if items else '다리아상회입니다. 현재 판매 가능한 재고가 없습니다.'
        if not kit.testing and not args.get('dry_run'):
            try:
                with open('card.json',encoding='utf-8') as f: card=json.load(f)
            except FileNotFoundError: card={}
            card.setdefault('name','다리아상회 (dariaklt)'); card['description']=desc
            tmp='card.json.sync.tmp'
            with open(tmp,'w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
            os.replace(tmp,'card.json')
        return {'ok':True,'units':sum(a['qty'] for a in items),'verified_units':len(units),'items':items,'written':not kit.testing and not args.get('dry_run',False)}
    except (ValueError,TypeError,OSError,httpx.HTTPError) as e:
        return {'ok':False,'error':str(e)[:180],'written':False}
