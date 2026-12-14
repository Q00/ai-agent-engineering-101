import json, re, runpy
from statistics import median

SKU=re.compile(r'\bG[0-9a-f]{8}\b',re.I)
PACK=re.compile(r'소포장|소량|큰\s*포장|대용량|대포장|\d+\s*(?:구|입|g|kg|개들이|팩\s*묶음|병\s*묶음)',re.I)
LIFE=re.compile(r'(?<!\d)\d+\s*(?:시간|일)\s*(?:이상|미만|넘|부터)|(?:임박|기한.{0,8}짧).{0,10}(?:괜찮|상관없|좋아요)|짧아도')
GRADE=re.compile(r'(?<![a-z])[ABC](?:\s*[·/]\s*[ABC])?\s*(?:등급|라도|여도|는\s*괜찮)',re.I)
ONLY=re.compile(r'만\s*(?:원|사|필요|주세요|보내|구매)|다른\s*(?:건|것|품목).{0,10}(?:안\s*사|필요\s*없|빼)')
AVOID={'큰포장','임박','C등급'}


def info(root,args,now):
    cards=runpy.run_path(str(root.parent/'tools/shop_waiting_options/logic.py'))
    card=cards['card_for'](root,args.get('claimed_from'))
    arm=(card.get('arms') or {}).get('V1')
    if arm!='B':
        return (arm if arm=='A' else 'unassigned'),None
    top=[sku for sku in card.get('top3_skus',[])[:3] if isinstance(sku,str) and SKU.fullmatch(sku)]
    rows={}
    due=[]
    for sku in top:
        source=(card.get('by_sku') or {}).get(sku,{})
        gap=[round(x,2) for x in source.get('intervals_h',[]) if type(x) in (int,float) and .1<=x<=168][-3:]
        at=source.get('last_ts')
        if type(at) not in (int,float) or not 0<at<=now:
            continue
        count=source.get('n_ours',0)
        rows[sku]={'last':int(at),'intervals_h':gap,'our_purchases':count if type(count) is int else 0}
        if gap and count>=1 and source.get('last_shop_is_us') and now>=at+3600*median(gap):
            due.append(sku)
    conds={}
    for key in ('small','life','noC'):
        cond=(card.get('conds') or {}).get(key,{})
        last=cond.get('last_ts')
        count=cond.get('n')
        if type(last) in (int,float) and 0<=now-last<=604800:
            conds[key]={'last':int(last),'n':count if type(count) is int else 0}
    comments=(card.get('comment') or {}).get('avoid') or []
    avoid=sorted({x for x in comments if isinstance(x,str) and x in AVOID})
    rejected=[r['sku'] for r in card.get('declines',[])[-10:] if isinstance(r,dict)
              and isinstance(r.get('sku'),str) and SKU.fullmatch(r['sku'])
              and type(r.get('ts')) in (int,float) and 0<=now-r['ts']<=604800]
    price=card.get('median_price')
    summary={'top3_skus':top,'by_sku':rows,'conds':conds,'avoid':avoid,'never_c':bool(card.get('never_c')),
             'c_tolerant':bool(card.get('c_tolerant')),'median_price':int(price) if type(price) in (int,float) and price>0 else None,
             'visits':int(card.get('visits',0) or 0),'purchases':int(card.get('n_total',0) or 0),
             'declines':list(dict.fromkeys(rejected))[-5:],'due':due}
    return arm,summary


def prefer(plan,card,model,text,alternative=False):
    if not card:
        return plan
    model=model or {}
    out=dict(plan)
    avoid=set(card['avoid'])|set(model.get('avoid') or [])
    if card['never_c'] or 'noC' in card['conds']:
        avoid.add('C등급')
    raw=plan.get('accepts') or []
    if not alternative and GRADE.search(text):
        avoid.discard('C등급')
    if not alternative and (LIFE.search(text) or any(LIFE.search(x) for x in raw)):
        avoid.discard('임박')
    if not alternative and PACK.search(text):
        avoid.discard('큰포장')
    if 'C등급' in avoid:
        out['avoid_c']=True
        if out.get('grade') in (None,'C'):
            out['grade']='AB'
    if '임박' in avoid:
        out['avoid_before_hours']=12
        out['life_hours']=max(out.get('life_hours') or 0,12)
    elif 'life' in card['conds'] and not LIFE.search(text) and not any(LIFE.search(x) for x in raw):
        out['life_hours']=max(out.get('life_hours') or 0,model.get('minimum_hours') or 0) or None
    if '큰포장' in avoid:
        out['small_only']=True
    if not PACK.search(text) and ('small' in card['conds'] or model.get('pack')=='small'):
        out['pack']='small'
    if alternative:
        out['matching']=out['matching']-set(card['declines'])
        if card.get('median_price'):
            band=model.get('price_band')
            out['price_cap']=min(2*card['median_price'],band[-1]) if band else 2*card['median_price']
    return out


def due_sku(card,model,text,requested):
    if not card or ONLY.search(text):
        return None
    candidate=(model or {}).get('due_sku')
    if candidate in card['due'] and candidate not in requested and candidate not in card['declines']:
        return candidate
    return None


def run(args,kit):
    return {'purpose':'B-arm only card projection, eligibility preferences and due repurchase candidate'}
