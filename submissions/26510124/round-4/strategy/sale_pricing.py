"""Six-hour local price reviews using existing verified observations; no market calls."""
import hashlib
import json
import math
from pathlib import Path

from strategy.reactive import read, save
from strategy.sale_reference import recent_reference, premium_reference


def revision(config):
    return hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()


def price_review(root, data, now, config):
    """Caller holds execution_lock after observation completion. Existing JWTs stay intact."""
    rule=config.get('price_review',{})
    if rule.get('enabled') is not True:return []
    interval=rule['interval_seconds'];discount=rule['markdown_percent']
    if type(interval)!=int or interval!=21600 or type(discount)!=int or not 0<=discount<=5:
        raise ValueError('Invalid price review policy')
    at=data.get('observed_at');proof=data.get('purchase_reconciliation',{})
    if (type(at) not in (int,float) or not 0<=now-at<=300
            or proof.get('checked_at')!=at or proof.get('pending_outgoing_wei')!=0
            or data.get('errors')!=[] or data.get('service',{}).get('unresolved')!=[]):return []
    root=Path(root);path=root/'.local/sale-price-reviews.json'
    book=read(path,{}) if not path.exists() else read(path)
    if not isinstance(book,dict):raise ValueError('Price reviews unreadable')
    raw=read(root/'state/shop/evidence_raw.json')
    if not isinstance(raw,dict) or raw.get('observed_at')!=at:return []
    from strategy.runtime import inventory_seller_terms
    changed=[];cfg_hash=revision(config)
    # Do not allow cached reviews to feed back into their own baseline.
    baseline=dict(data,sale_price_reviews={},market_prices={})
    for unit in data['units']:
        old=book.get(unit['id'],{})
        same=(old.get('sku')==unit['sku'] and old.get('grade')==unit['grade']
              and old.get('policy_revision')==cfg_hash
              and type(old.get('reviewed_at')) in (int,float)
              and 0<=now-old['reviewed_at'])
        if same and now-old['reviewed_at']<interval:continue
        try:
            terms=inventory_seller_terms(unit,baseline,config,now)
            ref=recent_reference(raw,unit['sku'],unit['grade'],now)
            market=ref['actual_sale_price']
            listing=data.get('catalog',{}).get(unit['sku'],{}).get('list_price')
            if market is not None and type(listing)==int and listing>0:market=min(market,listing)
            floor=terms['price_floor']
            opening=terms.get('opening_price',floor)
            if 'clearance' in terms:
                price=opening;basis=terms['clearance']['stage']
            elif same and type(old.get('price'))==int and old['price']>0:
                # One bounded markdown per review, never once per request/poll.
                price=max(floor,min((old['price']*(100-discount)+99)//100,
                                    market if market is not None else old['price']))
                basis='six_hour_markdown'
            else:
                price=max(floor,market if market is not None else opening)
                basis='recent_same_grade_sales' if market is not None else 'verified_cost_floor'
                # Owner's premium products (rice): the first six hours open at a price several buyers
                # recently paid at the high end, never above list. Unsold after that, the next review
                # goes back to the ordinary reference through the markdown branch above.
                high=premium_price(config,data,raw,unit,now)
                if high is not None and type(listing)==int and listing>0:high=min(high,listing)
                if high is not None and high>price:price=high;basis='premium_recent_high'
            book[unit['id']]={'sku':unit['sku'],'grade':unit['grade'],'price':price,
                'reviewed_at':now,'next_review_at':now+interval,'policy_revision':cfg_hash,
                'basis':basis,'reference_price':market,'sale_seqs':ref['sale_seqs'],
                'price_floor_at_review':floor}
            changed.append(unit['id'])
        except (KeyError,TypeError,ValueError,OverflowError):
            continue  # Missing current grade/market clock never fabricates a price.
    if changed:save(path,book)
    return changed


def premium_price(config, data, raw, unit, now):
    rule=config.get('premium',{})
    if rule.get('enabled') is not True:return None
    words=rule.get('name_words');count=rule.get('min_sales')
    if (not isinstance(words,list) or not words or any(not isinstance(w,str) or not w for w in words)
            or type(count)!=int or not 2<=count<=20):raise ValueError('Invalid premium policy')
    name=data.get('catalog',{}).get(unit['sku'],{}).get('name')
    if not isinstance(name,str) or not any(word in name for word in words):return None
    return premium_reference(raw,unit['sku'],unit['grade'],now,count)


def reviewed_terms(unit, data, terms, config, now):
    """The ordinary reviewed price, then the market analyst's fresh advice on top of it.

    Advice never applies to clearance stock, never goes under the unit's cost floor and never above list price.
    """
    terms=ordinary_terms(unit,data,terms,config,now)
    # Owner's ladder (strategy/price_ladder.py): B-grade food opens at the product's level, and the analyst's
    # decision below may move it only one step either way.
    from strategy.price_ladder import band
    limits=band(unit,data,terms,config)
    if limits:
        terms=dict(terms,opening_price=limits[1],price_ladder={'percent':limits[3],'low':limits[0],'high':limits[2],
                                                               'ordinary_price':terms.get('opening_price',terms['price_floor'])})
    row=(data.get('market_prices') or {}).get(unit['id'])
    if 'clearance' in terms or not isinstance(row,dict):return terms
    at,until,price=row.get('at'),row.get('expires'),row.get('price')
    if (row.get('sku')!=unit['sku'] or row.get('grade')!=unit['grade'] or type(price)!=int or price<=0
            or type(at) not in (int,float) or type(until) not in (int,float) or not at<=now<until):return terms
    floor=terms['price_floor'];listing=data.get('catalog',{}).get(unit['sku'],{}).get('list_price')
    price=max(floor,min(price,listing) if type(listing)==int and listing>0 else floor)
    if limits:price=max(limits[0],min(price,limits[2]))
    return dict(terms,opening_price=price,market_price={'at':at,'reason':str(row.get('reason',''))[:300],
                                                        'ordinary_price':terms.get('opening_price',floor)})


def ordinary_terms(unit, data, terms, config, now):
    """Quote consumers share one review; current cost/quality floors always win."""
    if config.get('price_review',{}).get('enabled') is not True or 'clearance' in terms:return terms
    row=data.get('sale_price_reviews',{}).get(unit['id'],{})
    at=row.get('reviewed_at');interval=config['price_review']['interval_seconds']
    if (row.get('sku')!=unit['sku'] or row.get('grade')!=unit['grade']
            or row.get('policy_revision')!=revision(config)
            or type(at) not in (int,float) or not math.isfinite(at)
            or not 0<=now-at<=interval+300 or type(row.get('price'))!=int or row['price']<=0):return terms
    return dict(terms,opening_price=max(terms['price_floor'],row['price']),
                price_review={k:row[k] for k in ('reviewed_at','next_review_at','basis','reference_price','sale_seqs')})
