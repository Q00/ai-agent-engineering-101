import json
import time

def active_suppression(snapshot,control,now):
    try:
        if (snapshot['mode']!='operating' or snapshot['condition']!='active'
                or snapshot['starts_at']!=control['starts_at'] or not -5<=now-snapshot['at']<=600):
            return set()
        return {sku for sku,val in snapshot['suppress'].items()
                if val.get('checkouts_6h',0)>=10 and val.get('settled_6h')==0}
    except (KeyError,TypeError,AttributeError):
        return set()

def suppression_items(root,now):
    try:
        control=json.loads((root/'checkout-suppression-policy.json').read_bytes())
        snapshot=json.loads((root/'night-measurements.json').read_bytes())['checkout_suppression']
    except (OSError,ValueError,TypeError,KeyError):
        return set()
    return active_suppression(snapshot,control,now)

def named_candidate(unit,catalog,now):
    if not unit.get('unit') or unit.get('status','stock')!='stock' or unit.get('grade') not in ('A','B','C'):
        return False
    expires=unit.get('expires_at')
    kind=unit.get('kind') or catalog.get(unit['sku'],{}).get('kind')
    if kind=='food':
        return type(expires) in (int,float) and expires>now+1800
    return expires is None or type(expires) in (int,float) and expires>now


def suppress_scope(fixed,allowed,groups,stock,catalog,blocked,now=None):
    if not blocked:
        return fixed,allowed,groups,stock,set()
    now=int(time.time()) if now is None else now
    named_blocked=set(fixed)&blocked
    named={u['sku'] for u in stock if u['sku'] in named_blocked and named_candidate(u,catalog,now)}
    counts={}
    for unit in stock:
        sku=unit['sku']
        if sku not in blocked and unit.get('grade') in ('A','B'):
            category=catalog.get(sku,{}).get('category')
            if category:
                grade_counts=counts.setdefault(category,{})
                grade_counts[sku]=grade_counts.get(sku,0)+1
    updated={}
    hits=set()
    only_ab=set()
    covered=set().union(*(set(skus) for skus in groups.values())) if groups else set()
    all_groups={**groups,**{sku:[sku] for sku in (set(fixed)&blocked)-covered}}
    for label,skus in all_groups.items():
        bad=set(skus)&blocked
        if not bad:
            updated[label]=skus
            continue
        if bad&named:
            updated[label]=[sku for sku in skus if sku in named]
            continue
        hits.add(label)
        found={}
        for sku in bad:
            category=catalog.get(sku,{}).get('category')
            found.update(counts.get(category,{}))
        choices=sorted(found,key=lambda sku:(-found[sku],sku))[:3]
        only_ab.update(choices)
        updated[label]=choices
    visible=[u for u in stock if (u['sku'] not in blocked
             or (u['sku'] in named and named_candidate(u,catalog,now)))
             and (u['sku'] not in only_ab or u.get('grade') in ('A','B'))]
    mapped=(set(allowed)-blocked)|named|only_ab
    return (set(fixed)-blocked)|named,mapped,updated,visible,hits


def run(args,kit):
    return {'supported':'live named-item exception and A/B alternatives for suppressed checkout SKUs'}
