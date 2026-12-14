"""Compute whole-credit market references and price/stock protections from a complete ledger."""
from collections import defaultdict
from statistics import median

HOUR = 3600
PRIMARY = frozenset(('G08f8a849', 'Gab7c8b3d', 'G02f9f99c', 'G159be1f8',
                     'G82c2dc86', 'G045659e8', 'G6e208aec', 'G3c4127d8', 'G5c96ee78'))


def shop_key(value):
    return str(value or '').strip().rstrip('/').casefold()


def references(events, aliases, now):
    """Use other shops' price-visible settlements for each SKU. Coverage is checked by the collector."""
    own = {'sungjinho', *(shop_key(alias) for alias in aliases)}
    recent, day = defaultdict(list), defaultdict(list)
    for event in events:
        timestamp = event['ts']
        if event.get('kind') != 'settle' or event.get('round', 4) != 4 or not now - 24 * HOUR <= timestamp < now:
            continue
        data = event.get('data') or {}
        sku, price = data.get('sku'), data.get('amount')
        shop = shop_key(data.get('shop') or data.get('seller'))
        if (not isinstance(sku, str) or not sku or not shop or shop in own or data.get('sealed')
                or type(price) is not int or price <= 0):
            continue
        day[sku].append(price)
        if timestamp >= now - 6 * HOUR:
            recent[sku].append(price)
    refs = {}
    for sku in sorted(PRIMARY | day.keys()):
        short, long = recent[sku], day[sku]
        short_price = market_median(short)
        use_short = len(short) >= 5
        refs[sku] = {'samples_6h': len(short), 'samples_24h': len(long),
                     'purchase_median_6h': short_price,
                     'sale_median': short_price if use_short else market_median(long),
                     'sale_window_hours': 6 if use_short else 24}
    return refs


def market_median(prices):
    if not prices:
        return None
    return int(median(prices))


def purchase_eligible(*, cost, fees, sale_floor, median_6h):
    """Honor both the stated acquisition cap and the existing all-in seller floor."""
    if not all(type(value) is int and value >= 0 for value in (cost, fees, sale_floor, median_6h)):
        return None
    if not cost or not sale_floor or not median_6h:
        return None
    return cost <= (median_6h * 100) // 102 - fees and sale_floor <= median_6h


def ordinary_sale(market_price, sale_floor):
    if not all(type(value) is int and value > 0 for value in (market_price, sale_floor)):
        return 'no_reference', None
    if sale_floor > market_price:
        return 'needs_verified_cost_special', None
    return 'market_median', market_price


def should_revert(before, after, *, periods_complete):
    return bool(periods_complete and type(before) is int and type(after) is int and 0 <= after < before)

"""Runtime adapter. The same ledger snapshot feeds sale and supply decisions."""
import json
from pathlib import Path

FLAG = 'market-median-policy.json'
SNAPSHOT = 'market-median-policy-refs.json'
PURCHASE_SNAPSHOT = 'market-median-policy-purchase-refs.json'


def marked_reference(state, arm, sku, now):
    if arm == 'sale' and sku not in PRIMARY:
        return None
    try:
        flag = json.loads((state / FLAG).read_bytes())
        if not flag.get(arm) is True:
            return None
        source = PURCHASE_SNAPSHOT if arm == 'purchase' else SNAPSHOT
        max_age = 900 if arm == 'purchase' else HOUR + 300
        snapshot = json.loads((state / source).read_bytes())
        if (snapshot.get('complete') is not True or type(snapshot.get('as_of')) is not int
                or not 0 <= now - snapshot['as_of'] <= max_age):
            return None
        field = 'purchase_median_6h' if arm == 'purchase' else 'sale_median'
        value = snapshot['refs'][sku].get(field)
        return value if type(value) is int and value > 0 else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def market_ordinary_override(row, request, fees, quotation, seller_floor):
    if row.get('grade') not in ('A', 'B') or quotation.get('approved_below_cost') or quotation.get('reference') == 'food_clearance':
        return False, None
    price = marked_reference(Path('state'), 'sale', row.get('sku'), fees['now'])
    if price is None:
        return False, None
    floor = seller_floor(row, quotation, fees)
    selected, amount = ordinary_sale(price, floor)
    if (selected != 'market_median' or amount > row['list_price']
            or request.get('exact_price') not in (None, amount)):
        return True, None
    return True, {**quotation, 'price': amount, 'floor': floor, 'economic_floor': floor,
                  'grade_floor': floor, 'ceiling': amount, 'grade_ceiling': amount,
                  'grade_eligible': True, 'reference': 'same_sku_market_median', 'note': ''}


PRIMARY_PURCHASE_HEADROOM_SKUS = frozenset({
    'G08f8a849','Gab7c8b3d','G045659e8','G82c2dc86',
    'G02f9f99c','G159be1f8','G6e208aec','G5c96ee78',
})
# C-011 (owner 12/12 "다 바로해"): economic split requote for egg, mackerel and kimchi A/B lots only.
ECONOMIC_REQUOTE_SKUS = frozenset({'Gab7c8b3d','G82c2dc86','G02f9f99c'})
PRIMARY_PURCHASE_HEADROOM_MARKER = 'primary-purchase-headroom.json'
PRIMARY_PURCHASE_HEADROOM_COHORT = 'primary-purchase-headroom-cohorts.jsonl'


def headroom_ceiling(market_cap, owner, market_extra_percent, minimum_margin_percent):
    if type(owner) is not int or owner <= 0:
        return market_cap
    return max(market_cap, min(market_cap*(100+market_extra_percent)//100,
                               owner*(100-minimum_margin_percent)//100))


def primary_purchase_headroom(response, body, *, state, catalog, market, clock, audit, owners, economics, trial=None):
    sku = body.get('sku')
    if sku not in PRIMARY_PURCHASE_HEADROOM_SKUS or response.status_code!=402:
        return None
    marker = economics['read'](state/PRIMARY_PURCHASE_HEADROOM_MARKER,{})
    active = isinstance(marker,dict) and marker.get('enabled') is True
    if not active:
        return None
    import httpx
    try:
        offer=response.json()
        units=offer['units']
        if not isinstance(units,list) or not units or any(not isinstance(unit,dict) for unit in units):
            raise ValueError('unit proof missing')
    except (ValueError,KeyError,TypeError,AttributeError):
        return httpx.Response(422,json={'error':'primary_purchase_quote_evidence_unavailable'})
    if not any(unit.get('grade') in ('A','B') for unit in units):
        return None
    now=int(clock())
    market_cap=marked_reference(state,'purchase',sku,now)
    fee,bps=market.get('network_fee_credits'),market.get('market_fee_bps')
    if market_cap is None or type(fee) is not int or fee<0 or type(bps) is not int or not 0<=bps<10000:
        return httpx.Response(422,json={'error':'primary_purchase_reference_unavailable'})
    metadata=catalog[sku]
    qty=body.get('qty')
    extra,margin=marker.get('market_extra_percent'),marker.get('minimum_margin_percent')
    disabled=marker.get('disabled_skus')
    use_extra=(type(extra) is int and 0<=extra<=5 and type(margin) is int and 5<=margin<100
               and isinstance(disabled,dict) and sku not in disabled)
    estimate_fees=(fee+1)//2+(market_cap*bps+9999)//10000
    strict=market_cap*100//102-estimate_fees

    def caps(unit):
        grade=unit['grade']
        floor=economics['floor_amount'](unit,metadata,market,qty)
        cap=market_cap
        if (use_extra and grade in ('A','B') and type(floor) is int and floor>market_cap
                and type(unit.get('expires_at')) in (int,float) and unit['expires_at']>=now+12*3600):
            cap=headroom_ceiling(market_cap,owners.get((sku,grade)),extra,margin)
        return {'verified':True,'market':cap,'grade':cap,'owner':None,
                'strict_cost_ceiling':strict if cap==market_cap else None}

    def record(row):
        audit({**row,'rule':'primary_market_headroom','median_6h':market_cap,'at':now})

    decision=evaluate(body,offer,metadata,market,economics['floor_amount'],caps)
    if decision is None or decision.unknown:
        return httpx.Response(422,json={'error':'primary_purchase_quote_evidence_unavailable'})
    if decision.blocked:
        if trial is not None:
            eligible = _purchase_stockout_candidate(
                response, body, units, decision, metadata, market_cap, owners, state, now, trial, record)
            if eligible is not None:
                proof, prospective = eligible
                if proof is not None:
                    response.extensions['r4_purchase_stockout_exact'] = proof
                    return response
                denial = before_payment(lambda _:response,body,metadata,market,economics['floor_amount'],
                                        caps,True,record,now=now)
                token, existing = denial.extensions['restock_sellable_requote']
                denial.extensions['restock_sellable_requote'] = (token, max(existing,prospective.count))
                allowed = {r.get('unit') or r.get('id') for r in units
                           if sha256((r.get('unit') or r.get('id')).encode()).hexdigest()[:12] in prospective.units}
                denial.extensions['r4_rejected_units'] = tuple(uid for uid in denial.extensions['r4_rejected_units']
                                                                 if uid not in allowed)
                return denial
        return before_payment(lambda _:response,body,metadata,market,economics['floor_amount'],
                              caps,True,record,now=now)
    headroom = []
    for unit in units:
        grade=unit['grade']
        floor=economics['floor_amount'](unit,metadata,market,qty)
        if grade in ('A','B') and floor>market_cap:
            headroom.append({'unit':unit.get('unit') or unit['id'],'grade':grade,'cost':unit['cost'],
                             'floor':floor,'cap':caps({**unit,'sku':sku})['market'],
                             'owner':owners.get((sku,grade))})
    if not headroom:
        return response
    try:
        cohort={'at':now,'sku':sku,'price_rule_epoch':marker['activated_at'],
                'quote_sha256':sha256(offer['quote'].encode()).hexdigest(),'units':headroom,
                'market_baseline':market_cap}
        economics['append'](state/PRIMARY_PURCHASE_HEADROOM_COHORT,[cohort])
        response.extensions['primary_purchase_headroom_cohort']=(offer['quote'],cohort)
    except (OSError,KeyError,TypeError):
        return httpx.Response(422,json={'error':'primary_purchase_cohort_unavailable'})
    return response


def sealed_quote_market_guard(response, body, *, state, catalog, market, clock, audit, economics):
    sku = body.get('sku')
    target = marked_reference(state, 'purchase', sku, int(clock()))
    if target is None or response.status_code != 402 or sku not in catalog:
        return response
    fee = market.get('network_fee_credits')
    bps = market.get('market_fee_bps')
    if type(fee) is not int or fee < 0 or type(bps) is not int or not 0 <= bps < 10000:
        return response
    estimated_fees = (fee + 1) // 2 + (target * bps + 9999) // 10000
    metadata = catalog[sku]

    def actual_cost_cap(unit):
        return {'verified': True, 'grade': target, 'market': target, 'owner': None,
                'strict_cost_ceiling': target * 100 // 102 - estimated_fees}

    def record(row):
        audit({**row, 'rule': 'same_sku_market_median_6h', 'median_6h': target,
               'estimated_sale_fees_credits': estimated_fees,'at':int(clock())})

    return before_payment(lambda _: response, body, metadata, market,
                          economics['floor_amount'], actual_cost_cap, True, record, now=clock())

"""A pre-payment sale-cap test for an immutable market supply quote."""
from dataclasses import dataclass
from hashlib import sha256

GRADES=frozenset({'A','B','C'})


@dataclass(frozen=True)
class LotDecision:
    blocked: tuple
    eligible: tuple
    unknown: tuple

    @property
    def requote_qty(self):
        return len(self.eligible) if self.blocked and not self.unknown else 0


def positive(value):
    return type(value) is int and value>0


def evaluate(order, offer, metadata, fees, floor_amount, sell_caps):
    """Never filter or pay a subset of the returned quote. Inspect its terms only."""
    sku,qty=order.get('sku'),order.get('qty')
    token,units=offer.get('quote'),offer.get('units')
    if (not isinstance(sku,str) or not positive(qty) or not isinstance(token,str)
            or not token.startswith('q-') or not isinstance(units,list) or len(units)!=qty
            or any(not isinstance(unit,dict) or unit.get('sku',sku)!=sku for unit in units)):
        return None
    identities=[unit.get('unit') or unit.get('id') for unit in units]
    if (any(not isinstance(uid,str) or not uid for uid in identities)
            or len(set(identities))!=qty or not positive(offer.get('total'))
            or any(not positive(row.get('cost')) or row.get('grade') not in GRADES for row in units)
            or offer['total']<sum(row['cost'] for row in units)):
        return None
    blocked,eligible,unknown=[],[],[]
    for uid,unit in zip(identities,units):
        grade=unit['grade']
        caps=sell_caps({**unit,'sku':sku})
        floor=floor_amount(unit,metadata,fees,qty)
        observed={'unit':sha256(uid.encode()).hexdigest()[:12],'grade':grade,
                  'cost':unit['cost'],'floor':floor}
        if (not positive(floor) or not isinstance(caps,dict) or caps.get('verified') is not True
                or not positive(caps.get('market')) or not positive(caps.get('grade'))
                or 'owner' not in caps or (caps['owner'] is not None and not positive(caps['owner']))):
            unknown.append(observed)
            continue
        strict=caps.get('strict_cost_ceiling')
        caps={k:caps[k] for k in ('market','grade','owner')}
        high=min(v for v in caps.values() if v is not None)
        facts={**observed,'effective_ceiling':high,'caps':caps}
        if floor>high or type(strict) is int and unit['cost']>strict:
            blocked.append(facts)
        elif grade in ('A','B'):
            eligible.append(facts)
    return LotDecision(tuple(blocked),tuple(eligible),tuple(unknown))


def before_payment(post, order, metadata, fees, floor_amount, sell_caps, enabled, record, now=None):
    """Attach only a count to the rejection; never amend the quoted units or amount."""
    import httpx
    response=post(order)
    if not enabled or response.status_code!=402:
        return response
    try:
        quoted=response.json()
    except ValueError:
        return response
    if not isinstance(quoted,dict):
        return response
    decision=evaluate(order,quoted,metadata,fees,floor_amount,sell_caps)
    if decision is None or not decision.blocked:
        return response
    token=quoted['quote']
    eligible = {u['unit'] for u in decision.eligible}
    identities = tuple(u.get('unit') or u.get('id') for u in quoted['units'])
    food = metadata.get('kind') == 'food'
    valid = {
        uid for uid, row in zip(identities, quoted['units'])
        if sha256(uid.encode()).hexdigest()[:12] in eligible and
        (not food or type(now) in (int, float) and type(row.get('expires_at')) in (int, float)
         and row['expires_at'] >= now + 12*3600)
    } if decision.requote_qty else set()
    qty = len(valid)
    try:
        record({'sku':order['sku'],'quote_digest':sha256(token.encode()).hexdigest()[:12],
                'event':'supply_sellable_floor','blocked':list(decision.blocked),
                'eligible_ab':list(decision.eligible),'unknown':list(decision.unknown),'requote_qty':qty})
    except OSError:
        qty=0
    evidence=(token,qty)
    return httpx.Response(422,json={'error':'floor_above_effective_sell_ceiling'},
                          extensions={'restock_sellable_requote':evidence,
                                      'r4_source_units': identities,
                                      'r4_rejected_units': tuple(uid for uid in identities if uid not in valid)})


def allowed_requote(order, response, *, pending, now, closes_at, wait, used, cap_allowed):
    """The existing quote throttle must permit this new, independently checked quote."""
    proof=response.extensions.get('restock_sellable_requote')
    if not isinstance(proof,tuple) or len(proof)!=2:
        return None
    token,qty=proof
    requested=order.get('qty')
    if (response.status_code!=422 or pending or used or not cap_allowed
            or not positive(requested) or not positive(qty) or not qty<requested
            or not isinstance(token,str) or not token.startswith('q-')
            or type(wait) not in (int,float) or wait<0 or now+wait>=closes_at-30):
        return None
    return {'sku':order['sku'],'qty':qty},token


def rollback_due(observed_minutes, baseline_minutes, *, comparable, primary=True):
    """A completed comparable primary-stockout window must exceed twice baseline."""
    if not comparable or not primary:
        return False
    if (type(observed_minutes) not in (int,float) or type(baseline_minutes) not in (int,float)
            or not (0<=observed_minutes<=24*60 and 0<baseline_minutes<=24*60)):
        return False
    return observed_minutes>2*baseline_minutes

"""Connect the isolated filter to the established economic and requote boundaries."""
from hashlib import sha256




def sale_caps(pricing, native_seller_quote, book, fees, metadata, market, reference, owners, lot_qty):
    """Read caps from the two existing calculators; an unverified component stays unknown."""
    def caps(unit):
        economic=pricing(unit,metadata,market,lot_qty,reference,owners)
        if economic.get('reference')!='market_median':
            return {'verified':False}
        sale={**metadata,**unit,'list_price':metadata.get('list_price'),
              'food':metadata.get('kind')=='food','status':'stock'}
        try:
            quote=native_seller_quote(sale,book,fees,None,True)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            return {'verified':False}
        grade=quote.get('grade_ceiling') if isinstance(quote,dict) else None
        retail=metadata.get('list_price')
        market_cap=economic.get('market_cap')
        owner=owners.get((unit['sku'],unit['grade']))
        if not all(positive(v) for v in (grade,retail,market_cap)) or (owner is not None and not positive(owner)):
            return {'verified':False}
        return {'verified':True,'grade':min(grade,retail),'market':market_cap,'owner':owner}
    return caps


def guarded_lot(post, catalog, market, reference, owners, book, native_quote, economics,
                *, policy_enabled, market_reference_fresh, now, record):
    def guard(body):
        metadata=catalog.get(body.get('sku'))
        qty=body.get('qty')
        if (not policy_enabled or not market_reference_fresh or not metadata or not positive(qty)):
            return post(body)
        raw_fee=market.get('network_fee_credits')
        if type(raw_fee) is not int or raw_fee<0:
            return post(body)
        seller_fees={**market,'now':int(now()),'network_fee_credits':(raw_fee+1)//2}
        checked=sale_caps(economics['pricing'],native_quote,book,seller_fees,
                          metadata,market,reference,owners,qty)
        return before_payment(post,body,metadata,market,economics['floor_amount'],checked,True,record,now=now())
    return guard



"""Read the pinned sale ceiling without recording a customer price event."""
import ast
from hashlib import sha256
from pathlib import Path


PIN='a882a6fa328b26b5ea97f3adf0e456b5d0f2b2405254965c9cb502de69640caf'


def load_read_only_sale_quote(path):
    source=Path(path).read_bytes()
    if sha256(source).hexdigest()!=PIN:
        raise ValueError('sale quote basis differs')
    tree=ast.parse(source)
    price=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='price')
    candidates=[node for node in price.body if isinstance(node,ast.Try)
                and any(isinstance(item,ast.Constant) and item.value=='price-decisions.jsonl'
                        for item in ast.walk(node))]
    if len(candidates)!=1:
        raise ValueError('sale price journal location changed')
    price.body.remove(candidates[0])
    namespace={'__file__':str(path),'__name__':'restock_price_basis'}
    exec(compile(tree,str(path),'exec'),namespace)
    return namespace['price']

def run_native_quote():
    return load_read_only_sale_quote(Path('tools/shop_quote/logic.py'))

def candidate_filter(raw, result, body, *, prior_approval, root, catalog, market,
                          references, owners, clock, audit, native_quote, economics):
    if prior_approval or raw.status_code != 402 or body.get('sku') not in catalog:
        return result
    if result.status_code not in (402, 422):
        return result
    if not references:
        return result
    marked = economics['read'](root/'restock-sellable-floor.json', {})
    if not isinstance(marked, dict) or marked.get('enabled') is not True:
        return result
    # The official bind passes only its own economic rejection or a valid 402 here.
    try:
        use_quote = native_quote()
    except (OSError, ValueError, StopIteration):
        return result
    guarded = guarded_lot(lambda _:raw, catalog, market, references, owners, {},
                          use_quote, economics, policy_enabled=True,
                          market_reference_fresh=True, now=clock, record=audit)
    checked = guarded(body)
    if checked is raw:
        return result
    return checked



import json
from collections import Counter
from fractions import Fraction
from hashlib import sha256

HOUR = 3600
GAS_CREDITS = 205

def read(path, default):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return default

def positive(value):
    if type(value) not in (str, int, float):
        return None
    try:
        number = Fraction(str(value))
    except (ValueError, ZeroDivisionError):
        return None
    return number if number > 0 else None

def ceil_div(n, d):
    return (n + d - 1) // d

def floor_amount(unit, metadata, market, lot_qty):
    cost, grade = unit.get('cost'), unit.get('grade')
    bps, fee = market.get('market_fee_bps'), market.get('network_fee_credits')
    if (type(cost) is not int or cost <= 0 or grade not in ('A','B','C')
            or type(lot_qty) is not int or lot_qty < 1
            or type(bps) is not int or not 0 <= bps < 10000 or type(fee) is not int or fee < 0):
        return None
    gas = ceil_div(GAS_CREDITS, lot_qty)
    margin = 104 if metadata.get('kind') != 'food' and grade == 'B' else 102
    principal = ceil_div((cost + gas) * margin, 100) + ceil_div(fee, 2)
    return ceil_div(principal * 10000, 10000 - bps)

def pricing(unit, metadata, market, lot_qty, reference, designated):
    sku, grade = unit.get('sku'), unit.get('grade')
    floor = floor_amount(unit, metadata, market, lot_qty)
    median = positive(reference.get(sku))
    retail = positive(metadata.get('list_price'))
    source = 'market_median' if median is not None else 'retail_90_percent'
    if median is None and retail is not None:
        median = retail * Fraction(9, 10)
    result = {'sku':sku, 'grade':grade, 'owner_price':designated.get((sku,grade)), 'floor':floor,
              'reference':source, 'median':float(median) if median is not None else None}
    if floor is None or median is None:
        return {**result, 'decision':'economic_inputs_unavailable'}
    cap = int(median * Fraction(115,100))
    intended = max(ceil_div(median.numerator,median.denominator),floor)
    feasible = floor <= cap
    shadow = min(intended,cap)
    owner = result['owner_price']
    decision = ('floor_above_market' if not feasible else
                'owner_price_below_floor' if type(owner) is int and owner < floor else 'eligible')
    return {**result, 'market_cap':cap, 'unclamped':intended, 'formula_price':shadow, 'feasible':feasible,
            'difference':shadow-owner if type(owner) is int else None, 'decision':decision}

def owner_prices(rows):
    out={}
    for row in rows if isinstance(rows,list) else ():
        if isinstance(row,dict) and row.get('sku') and row.get('grade') in ('A','B','C') and type(row.get('price')) is int:
            key=row['sku'],row['grade']
            out[key]=min(row['price'],out.get(key,row['price']))
    return out

def append(path, records):
    if records:
        with path.open('a',encoding='utf-8') as stream:
            stream.write(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in records))

def last_slot(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2)
            stream.seek(max(0,stream.tell()-16384))
            rows = stream.read().splitlines()
    except FileNotFoundError:
        return None
    for row in reversed(rows):
        try:
            return json.loads(row).get('slot')
        except ValueError:
            pass
    return None

def within_recording_window(path, slot, duration):
    try:
        with path.open() as stream:
            first=json.loads(stream.readline()).get('slot')
    except (FileNotFoundError,ValueError):
        return True
    return type(first) is not int or slot<first+duration


def shadow_price(root, slot, now, units, catalog, market, medians, designated, gas_basis):
    path = root/'price-formula-shadow.jsonl'
    if last_slot(path) == slot or not within_recording_window(path,slot,6*HOUR):
        return 0
    values = []
    for unit in units:
        sku = unit.get('sku')
        if sku not in catalog or unit.get('status','stock') != 'stock' or (unit.get('expires_at') or now+1) <= now:
            continue
        lot_qty = gas_basis.get(unit.get('unit'),1)
        result = pricing(unit,catalog[sku],market,lot_qty,medians,designated)
        values.append({'at':int(now),'slot':slot,'kind':'inventory','unit':unit.get('unit'),**result})
    append(path,values)
    return len(values)

def shadow_quantity(root, slot, now, context, catalog, reference, units):
    path = root/'buy-formula-shadow.jsonl'
    if last_slot(path) == slot or not within_recording_window(path,slot,24*HOUR):
        return 0
    inputs = reference.get('buy_shadow_inputs',{})
    plans = dict(context.get('plan',()))
    skus = sorted(set(context.get('owner',{})) | set(plans))
    levels = Counter(u['sku'] for u in units if u.get('status','stock')=='stock' and u.get('grade') in ('A','B')
                     and (u.get('expires_at') or now+1)>now)
    values = []
    for sku in skus:
        metadata, sample = catalog.get(sku,{}), inputs.get(sku,{})
        shelf = metadata.get('shelf_hours')
        if type(shelf) not in (int,float) or shelf <= 0:
            continue
        cap = 3 if shelf <= 48 else 8 if shelf < 720 else 24
        hours = sample.get('b_until_c_hours')
        life_source = 'recent_B_supply_median'
        if hours is None:
            hours = sample.get('a_until_c_hours')
            life_source = 'recent_A_supply_median'
        if hours is None:
            life_source = 'sample_unavailable'
        rate = sample.get('hourly_ab')
        cover = min(hours/2,cap) if hours is not None else None
        target = rate * cover if rate is not None and cover is not None else None
        present = levels[sku]
        suggested = max(0,int(target)-present) if target is not None and type(present) is int else None
        values.append({'at':int(now),'slot':slot,'sku':sku,'hourly_ab':rate,'hours_until_c':hours,
                       'life_source':life_source,'bundle_cap_hours':cap,'cover_hours':cover,
                       'target_ab_raw':round(target,4) if target is not None else None,
                       'suggested_qty':suggested,'planned_qty':plans.get(sku,0),'stock_ab':present,
                       'evidence_at':reference.get('at'),'mode':'shadow'})
    append(path,values)
    return len(values)

P1_PRIMARY_SKUS = frozenset({
    'Gab7c8b3d', 'G02f9f99c', 'G159be1f8', 'G82c2dc86', 'G045659e8', 'G6e208aec',
})


def primary_p1_proofs(root, sku, units, outcomes, metadata, now):
    if (sku not in P1_PRIMARY_SKUS or len(units)!=len(outcomes)
            or any(unit.get('sku',sku)!=sku or unit.get('grade') not in ('A','B') for unit in units)):
        return []
    switch=read(root/'primary-buy-p1-169.json',{})
    sale=read(root/'ordinary-floor-p1.json',{})
    if not isinstance(switch,dict) or switch.get('enabled') is not True:
        return []
    disabled=switch.get('disabled_skus',[])
    if not isinstance(disabled,list) or sku in disabled or not isinstance(sale,dict) or sale.get('enabled') is not True:
        return []
    cache=read(root/'c-prevention-market.json',{})
    if not isinstance(cache,dict):
        return []
    stamp=cache.get('p1_settled_at')
    if type(stamp) is not int or not 0<=now-stamp<=900:
        return []
    prices=cache.get('p1_settled_prices')
    grades=prices.get(sku) if isinstance(prices,dict) else None
    catalog_ceiling=metadata.get('list_price')
    if not isinstance(grades,dict) or type(catalog_ceiling) is not int:
        return []
    proofs=[]
    for unit in outcomes:
        if unit['decision']=='eligible':
            continue
        floor=unit.get('floor')
        if unit['decision']!='floor_above_market' or type(floor) is not int or not 0<floor<=catalog_ceiling:
            return []
        sales=grades.get(unit['grade'])
        if not isinstance(sales,list):
            return []
        evidence=[(ts,price) for item in sales
                  if isinstance(item,list) and len(item)==2
                  for ts,price in (item,)
                  if type(ts) in (int,float) and now-86400<ts<=now and type(price) is int and price>=floor]
        if not evidence:
            return []
        ts,price=max(evidence)
        proofs.append({'sku':sku,'grade':unit['grade'],'floor':floor,'market_cap':unit['market_cap'],
                       'settled_at':ts,'settled_price':price,'source_at':stamp})
    return proofs


def checkout_price_proven(raw, metadata, sku, floor, market, lot_qty, now):
    # The wholesale unit has no seller certificate until the market confirms receipt.
    # Use the shared price function and the current checkout eligibility contract.
    from pathlib import Path
    from runpy import run_path
    try:
        policy=run_path(str(Path('tools/shop_checkout_pricing/logic.py')))
        ordinary=run_path(str(Path('tools/shop_ordinary_price/logic.py')))
        pricer=ordinary['exact_p1_price']
    except (OSError,ImportError,KeyError,ValueError):
        return False
    row={**metadata,**raw,'sku':sku,'unit':raw.get('unit') or raw.get('id')}
    fees={**market,'network_fee_credits':ceil_div(market['network_fee_credits'],2),'now':now}
    request={'grade':row['grade'],'exact_price':floor}
    if type(raw.get('expires_at')) not in (int,float) or not policy['allowed'](row,request,now):
        return False
    quotation={'cost_with_supply_gas':row['cost']+ceil_div(GAS_CREDITS,lot_qty)}
    result=pricer(row,request,fees,quotation,policy['floor_amount'],{'price':floor})
    return result is not None and result['price']==floor


def owner_floor_proofs(root, sku, units, outcomes, metadata, now, owners, cache, market):
    switch=read(root/'owner-buy-p1-172.json',{})
    sale=read(root/'ordinary-floor-p1.json',{})
    if (not isinstance(switch,dict) or switch.get('enabled') is not True
            or not isinstance(switch.get('disabled_skus'),list) or sku in switch['disabled_skus']
            or not isinstance(sale,dict) or sale.get('enabled') is not True
            or sku not in owners or not isinstance(cache,dict)):
        return []
    runtime=read(root/'p1-172-unit-prices.json',{})
    if (not isinstance(runtime,dict) or runtime.get('complete') is not True
            or type(runtime.get('at')) is not int or not 0<=now-runtime['at']<=300
            or sku in runtime.get('expiry_unknown',())):
        return []
    stamp=cache.get('p1_settled_at')
    if type(stamp) is not int or not 0<=now-stamp<=900:
        return []
    limit=metadata.get('list_price')
    table=cache.get('p1_settled_prices',{})
    grades=table.get(sku,{}) if isinstance(table,dict) else {}
    if type(limit) is not int or not isinstance(grades,dict) or len(units)!=len(outcomes):
        return []
    identities=set()
    proofs=[]
    for unit,result in zip(units,outcomes):
        if not isinstance(unit,dict):
            return []
        uid=unit.get('unit') or unit.get('id')
        grade, cost, floor=result['grade'],unit.get('cost'),result.get('floor')
        if (not isinstance(uid,str) or not uid or uid in identities or unit.get('sku',sku)!=sku
                or grade not in ('A','B') or type(cost) is not int or type(floor) is not int
                or not 0<cost<floor<=limit):
            return []
        identities.add(uid)
        if result['decision']=='eligible':
            continue
        if result['decision'] not in ('floor_above_market','owner_price_below_floor'):
            return []
        samples=grades.get(grade)
        if not isinstance(samples,list):
            return []
        offers=[(ts,price) for pair in samples if isinstance(pair,list) and len(pair)==2
                for ts,price in (pair,) if type(ts) in (int,float) and now-86400<ts<=now
                and type(price) is int and price>=floor]
        if not offers:
            return []
        if not checkout_price_proven(unit,metadata,sku,floor,market,len(units),now):
            return []
        evidence_at,evidence_price=max(offers)
        proofs.append({'sku':sku,'unit':uid,'grade':grade,'cost':cost,'floor':floor,
                       'settled_at':evidence_at,'settled_price':evidence_price,'source_at':stamp})
    return proofs


def owner_172_on(root):
    marker=read(root/'owner-buy-p1-172.json',{})
    return isinstance(marker,dict) and marker.get('enabled') is True


OWNER_STOCKOUT_SKUS=frozenset({'Gab7c8b3d','G5c96ee78','G045659e8','G82c2dc86'})
OWNER_STOCKOUT_MARKER='restock-owner-cap-stockout.json'


def stockout_owner_offer(root, body, original, metadata, market, caps, now):
    sku=body['sku']
    switch=read(root/OWNER_STOCKOUT_MARKER,{})
    if (sku not in OWNER_STOCKOUT_SKUS or not isinstance(switch,dict) or switch.get('enabled') is not True
            or sku not in switch.get('skus',())):
        return None
    stock=read(root/'stock.json',{})
    stock_at=stock.get('observed_at')
    buckets=stock.get('units_by_sku')
    if (stock.get('source')!='authenticated_inventory' or type(stock_at) is not int
            or not 0<=now-stock_at<=180 or not isinstance(buckets,dict)):
        return None
    units=buckets.get(sku,[])
    if (not isinstance(units,list) or any(not isinstance(u,dict) for u in units)
            or any(u.get('status','stock')=='stock' and u.get('grade') in ('A','B')
                   and (u.get('expires_at') is None or not isinstance(u['expires_at'],(int,float))
                        or u['expires_at']>now) for u in units)):
        return None
    try:
        offer=original.json()
        def verified(unit):
            grade=unit.get('grade')
            owner=caps.get((sku,grade))
            retail=metadata.get('list_price')
            if grade not in ('A','B') or type(owner) is not int or type(retail) is not int or not 0<owner<=retail:
                return {'verified':False}
            return {'verified':True,'owner':owner,'grade':owner,'market':owner}
        decision=evaluate(body,offer,metadata,market,floor_amount,verified)
        if not decision or decision.blocked or decision.unknown or len(decision.eligible)!=body['qty']:
            return None
        return decision.eligible
    except (ValueError,KeyError,TypeError,AttributeError):
        return None


def bind(root, post, slot, clock, catalog, market, reference, designated, *, enforce=False, owner_scope=(), trial=None):
    import httpx
    pending={}
    headroom_pending={}
    # v3 (M1): the quote each request got from the tools inside, so a lot this gate does not hand out
    # can be voided in the mixed lot decision ledger.
    inner_post=post
    inner_answer={}
    def post(body):
        answer=inner_post(body)
        if body.get('sku'):
            inner_answer['last']=answer
        return answer
    def guarded(body):
        sku = body.get('sku')
        if trial is not None and sku is None and body.get('tx_hash'):
            _purchase_stockout_confirm(trial,root,body,int(clock()))
        if sku is None and body.get('tx_hash') and body.get('quote') in headroom_pending:
            try:
                record = headroom_pending[body['quote']]
                append(root/PRIMARY_PURCHASE_HEADROOM_COHORT,[{
                    **record,'event':'confirmation','tx_hash':body['tx_hash'],'confirmed_at':int(clock())}])
            except OSError:
                pass
        if sku is None and body.get('tx_hash') and body.get('quote') in pending:
            try:
                tx=body['tx_hash']
                record=pending[body['quote']]
                append(root/'p1-172-receipt-candidates.jsonl',[{
                    **record,'tx_hash':tx,'at':int(clock())}])
            except OSError:
                pass
        response=post(body)
        if response.status_code != 402 or sku not in catalog:
            return response
        headroom_guard=primary_purchase_headroom(response,body,state=root,catalog=catalog,market=market,
            clock=clock,audit=lambda row:append(root/'restock-sellable-floor.jsonl',[row]),
            owners=designated,economics=globals(),trial=trial)
        if trial is not None:
            _purchase_stockout_remember(trial,response,headroom_guard,int(clock()))
        if headroom_guard is not None:
            cohort=headroom_guard.extensions.get('primary_purchase_headroom_cohort')
            if cohort:
                headroom_pending[cohort[0]]=cohort[1]
            return headroom_guard
        market_guard = sealed_quote_market_guard(response, body, state=root, catalog=catalog,
            market=market, clock=clock, audit=lambda row:append(root/'restock-sellable-floor.jsonl',[row]),
            economics=globals())
        stockout_approval=None
        if market_guard is not response:
            if market_guard.status_code==422 and market_guard.extensions.get('restock_sellable_requote'):
                now=int(clock())
                stockout_approval=stockout_owner_offer(root,body,response,catalog[sku],market,designated,now)
            if stockout_approval is None:
                return market_guard
            try:
                append(root/'restock-sellable-floor.jsonl',[{
                    'event':'owner_cap_stockout_approved','slot':slot,'sku':sku,'at':now,
                    'qty':body['qty'],'eligible_ab':list(stockout_approval)}])
            except OSError:
                return market_guard
        try:
            payload = response.json()
        except ValueError:
            return response
        units, qty = payload.get('units'), body.get('qty')
        if not payload.get('quote') or not isinstance(units,list) or not units or len(units) != qty:
            return response
        outcomes = [pricing({**u,'sku':sku},catalog[sku],market,qty,reference,designated)
                    for u in units if isinstance(u,dict)]
        now=int(clock())
        # A primary C-mixed lot the mixed lot decision accepted is judged on its A/B units here.
        mixed_ok = (sku in STOCKOUT_PRIMARY and mixed_lot_split(units) is not None
                    and mixed_lot_gate(root, sku, units, now, slot))
        blocked = any(row['decision']=='floor_above_market' and not (mixed_ok and row.get('grade')=='C')
                      for row in outcomes)
        lot_average = lot_average_020(sku, outcomes, mixed_ok) if blocked else None
        if lot_average and lot_average['lot_average_ok']:
            blocked = False
        expanded=enforce and sku in owner_scope and owner_172_on(root)
        owner_block=expanded and any(row['decision']=='owner_price_below_floor' for row in outcomes)
        owner_average = owner_average_020b(sku, outcomes) if owner_block else None
        if owner_average and owner_average['owner_lot_average_ok']:
            owner_block = False
        proofs_172=(owner_floor_proofs(root,sku,units,outcomes,catalog[sku],now,owner_scope,
                                     read(root/'c-prevention-market.json',{}),market)
                    if expanded and (blocked or owner_block) else [])
        proofs=primary_p1_proofs(root,sku,units,outcomes,catalog[sku],now) if enforce and blocked and not expanded else []
        facts={'at':now,'slot':slot,'quote_qty':qty,'enforced':enforce,'would_reject':blocked,'units':outcomes}
        if lot_average:
            facts.update(lot_average)
        if owner_average:
            facts.update(owner_average)
        if proofs:
            token=payload.get('quote')
            if isinstance(token,str) and token:
                facts['p1_169']={'quote_sha256':sha256(token.encode()).hexdigest(),'proofs':proofs}
            else:
                proofs=[]
        approval=None
        if proofs_172:
            token=payload.get('quote')
            identifiers=[u.get('unit') or u.get('id') for u in units]
            if (isinstance(token,str) and token.startswith('q-') and type(payload.get('total')) is int
                    and payload['total']>=sum(u['cost'] for u in units)):
                approval={'quote_sha256':sha256(token.encode()).hexdigest(),'sku':sku,'approved_at':now,
                          'units':identifiers,'proofs':proofs_172,'total':payload['total']}
                facts['p1_172']=approval
            else:
                proofs_172=[]
        try:
            append(root/'supply-economic-gate.jsonl',[facts])
            if approval:
                append(root/'p1-172-receipt-candidates.jsonl',[approval])
                pending[token]=approval
                response.extensions['p1_172_verified']=(token,payload['total'])
        except OSError:
            proofs=[]
            proofs_172=[]
        if enforce and (blocked or owner_block) and not (proofs or proofs_172 or stockout_approval):
            result = httpx.Response(422,json={'error':'floor_above_market'})
            if sku in ECONOMIC_REQUOTE_SKUS and len(outcomes) == qty:
                eligible = sum(row['grade'] in ('A','B') and row.get('feasible') is True
                               for row in outcomes)
                if 0 < eligible < qty:
                    result.extensions['r4_egg_economic_requote_qty'] = eligible
            if 'r4_egg_economic_requote_qty' in result.extensions:
                return result
        else:
            result = response
        return candidate_filter(response, result, body, prior_approval=bool(proofs or proofs_172 or stockout_approval),
                                root=root,catalog=catalog,market=market,references=reference,
                                owners=designated,clock=clock,
                                audit=lambda row:append(root/'restock-sellable-floor.jsonl',[row]),
                                native_quote=run_native_quote,economics=globals())
    def settled(body):
        inner_answer.pop('last',None)
        result=guarded(body)
        raw=inner_answer.pop('last',None)
        if raw is not None and body.get('sku') in STOCKOUT_PRIMARY and result.status_code!=402:
            mixed_lot_settle(root,body['sku'],raw,result,int(clock()),slot)
        return result
    return settled

def run(args, kit):
    if getattr(kit,'testing',False) and args.get('op')=='price_fixture':
        return pricing(args['unit'],args['metadata'],args['market'],args['qty'],args['medians'],{})
    return {'supported':'landed floor, price shadow and purchase quantity shadow'}

"""Pure checks for the stockout purchase exception. The buyer owns quote and payment."""
from dataclasses import dataclass, replace
from fractions import Fraction
from statistics import median

HOUR = 3600
STOCKOUT_DAY = 24 * HOUR
# C-020: the 7 mains (same set as shop_checkout_pricing PRIMARY); G6e208aec and other PRIMARY keep the old rule.
LOT_AVERAGE_020 = frozenset({'G08f8a849','Gab7c8b3d','G02f9f99c','G045659e8','G82c2dc86','G5c96ee78','G159be1f8'})


def lot_average_020(sku, outcomes, mixed_ok=False):
    """C-020 (12/13 owner "ㅇㅇ 실시"): a primary lot is judged on its A/B average, sum(floor) <= sum(market_cap).
    Only A/B units may be above market; a C unit above market blocks unless the mixed lot decision accepted it.
    Any missing input returns None and the old per-unit rule stands."""
    try:
        if sku not in LOT_AVERAGE_020:
            return None
        ab=[row for row in outcomes if row.get('grade') in ('A','B')]
        if not ab or any(type(row.get('floor')) is not int or type(row.get('market_cap')) is not int for row in ab):
            return None
        if any(row.get('decision')=='floor_above_market' and row.get('grade') not in ('A','B')
               and not (mixed_ok and row.get('grade')=='C') for row in outcomes):
            return None
        floor_sum=sum(row['floor'] for row in ab)
        cap_sum=sum(row['market_cap'] for row in ab)
        return {'lot_average_ok':floor_sum<=cap_sum,'floor_sum':floor_sum,'cap_sum':cap_sum}
    except Exception:
        return None


def owner_average_020b(sku, outcomes):
    """C-020b (12/13 owner "계란 실익잇는쪽이면 해"): for egg Gab7c8b3d only, owner_price_below_floor is judged on the lot,
    sum(A/B floor) <= sum(A/B owner price). A non-A/B unit below its owner price, or any missing input, keeps the old rule."""
    try:
        if sku!='Gab7c8b3d':   # owner approved for egg only
            return None
        ab=[row for row in outcomes if row.get('grade') in ('A','B')]
        if not ab or any(type(row.get('floor')) is not int or type(row.get('owner_price')) is not int for row in ab):
            return None
        if any(row.get('decision')=='owner_price_below_floor' and row.get('grade') not in ('A','B') for row in outcomes):
            return None
        floor_sum=sum(row['floor'] for row in ab)
        price_sum=sum(row['owner_price'] for row in ab)
        return {'owner_lot_average_ok':floor_sum<=price_sum,'owner_floor_sum':floor_sum,'owner_price_sum':price_sum}
    except Exception:
        return None


STOCKOUT_PRIMARY = frozenset({
    'G08f8a849', 'Gab7c8b3d', 'G045659e8', 'G82c2dc86',
    'G02f9f99c', 'G159be1f8', 'G6e208aec', 'G5c96ee78',
})


@dataclass(frozen=True)
class StockoutSale:
    unit: str
    sku: str
    grade: str
    at: int
    price: int


@dataclass(frozen=True)
class StockoutProof:
    sku: str
    unit: str
    grade: str
    market_cap: int
    economic_floor: int
    configured_price: int
    expires_at: int
    opening_ab: int
    window_exception_units: int
    total_quote: int
    day_paid: int
    day_sale_cost: int
    prior_gate: str
    normal_guards_pass: bool
    floor_protection_proven: bool


@dataclass(frozen=True)
class StockoutOutcome:
    unit: str
    bought_at: int
    resolved_at: int
    result: str
    floor: int
    sold_price: int | None
    net: int


@dataclass(frozen=True)
class StockoutScope:
    window_limit: int = 1
    reviewed_at: int | None = None
    pause_until: int | None = None
    terminal_through: int = -1
    bought_through: int = -1
    margin_bp: int = 500
    ab_zero_since: int | None = None
    margin_moved_at: int | None = None
    mix_cover_h: float = 2.0
    mix_moved_at: int | None = None


def sale_median(sales, sku, grade, now):
    values = {}
    for sale in sales:
        if sale.sku != sku or sale.grade != grade or not now - STOCKOUT_DAY <= sale.at < now:
            continue
        if not sale.unit or type(sale.price) is not int or sale.price <= 0:
            return None, 0
        if sale.unit in values and values[sale.unit] != sale:
            return None, 0
        values[sale.unit] = sale
    if len(values) < 3:
        return None, len(values)
    return median([Fraction(sale.price) for sale in values.values()]), len(values)


def decide(proof, sales, scope, now, *, continuous_own_settlements):
    if (proof.sku not in STOCKOUT_PRIMARY or proof.grade not in ('A', 'B') or not proof.unit
            or proof.opening_ab != 0 or proof.prior_gate != 'market_cap_only'):
        return 'outside_stockout_market_exception', None, 0
    numeric = (proof.market_cap, proof.economic_floor, proof.configured_price,
               proof.expires_at, proof.window_exception_units, proof.total_quote,
               proof.day_paid, proof.day_sale_cost, scope.window_limit, proof.opening_ab)
    if (any(type(value) is not int or value < 0 for value in numeric)
            or min(proof.market_cap, proof.economic_floor, proof.configured_price, proof.total_quote) <= 0
            or not 1 <= scope.window_limit <= 3):
        return 'invalid_purchase_evidence', None, 0
    if proof.normal_guards_pass is not True or proof.expires_at - now < 12 * HOUR:
        return 'existing_purchase_guard', None, 0
    if proof.floor_protection_proven is not True:
        return 'same_unit_floor_unproven', None, 0
    if not proof.market_cap < proof.economic_floor <= proof.configured_price:
        return 'outside_price_bounds', None, 0
    if scope.pause_until is not None and now < scope.pause_until:
        return 'sku_paused', None, 0
    if proof.window_exception_units >= scope.window_limit:
        return 'sku_window_limit', None, 0
    if (proof.day_paid + proof.total_quote) * 5 > proof.day_sale_cost * 6:
        return 'day_purchase_cost_limit', None, 0
    if continuous_own_settlements is not True:
        return 'own_settlement_evidence_incomplete', None, 0
    center, count = sale_median(sales, proof.sku, proof.grade, now)
    if center is None or center * 10000 < proof.economic_floor * (10000 + scope.margin_bp):
        return 'own_settled_median_below_minimum', center, count
    return 'eligible_for_existing_payment', center, count


def stockout_review(scope, outcomes, now, *, continuous_unit_evidence):
    """Review exact-unit terminal evidence. Pause applies only to this SKU."""
    if continuous_unit_evidence is not True:
        return scope
    by_unit = {}
    for row in outcomes:
        if (not row.unit or row.result not in ('stock', 'sold', 'expired', 'downgraded')
                or not row.bought_at <= row.resolved_at <= now or row.floor <= 0
                or type(row.net) is not int
                or row.result == 'sold' and (type(row.sold_price) is not int or row.sold_price <= 0)
                or row.unit in by_unit and by_unit[row.unit] != row):
            return scope
        by_unit[row.unit] = row
    if scope.pause_until is not None and now < scope.pause_until:
        return scope
    rows = list(by_unit.values())
    terminal = [row for row in rows if row.result != 'stock']
    recent = [row for row in terminal if row.resolved_at > scope.terminal_through]
    adverse = sum(row.result != 'sold' or row.sold_price < row.floor for row in terminal)
    if recent and (adverse * 10 > 3 * len(terminal) or sum(row.net for row in terminal) < 0):
        return replace(scope, window_limit=1, reviewed_at=now, pause_until=now+STOCKOUT_DAY,
                     margin_bp=min(500,scope.margin_bp+250), margin_moved_at=now,
                     terminal_through=max(row.resolved_at for row in terminal),
                     bought_through=now-STOCKOUT_DAY)
    if scope.reviewed_at is not None and now-scope.reviewed_at < 6*HOUR:
        return scope
    mature = [row for row in rows if scope.bought_through < row.bought_at <= now-STOCKOUT_DAY]
    purchased_at_floor = sum(row.result == 'sold' and row.sold_price >= row.floor
                             and row.resolved_at <= row.bought_at+STOCKOUT_DAY for row in mature)
    if mature and purchased_at_floor * 10 >= 7 * len(mature):
        return replace(scope,window_limit=min(3,scope.window_limit+1),reviewed_at=now,
                       pause_until=None,bought_through=now-STOCKOUT_DAY)
    return scope

"""A one-unit candidate adapter. No quote creation, payment, or retry code."""
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path


STOCKOUT_STATE = 'purchase-stockout-trial-evidence.json'
STOCKOUT_COHORT = 'purchase-stockout-trial-cohorts.jsonl'
STOCKOUT_FLAG = 'purchase-stockout-trial.json'
STOCKOUT_KST = timezone(timedelta(hours=9))


def source_rows(path):
    if not path.exists():
        return []
    with path.open() as stream:
        rows=[]
        for line in stream:
            if not line.endswith('\n'):
                raise ValueError('trial evidence write incomplete')
            rows.append(json.loads(line))
        return rows


def _stockout_record(path, row):
    with path.open('a') as stream:
        stream.write(json.dumps(row,separators=(',',':'))+'\n')
        stream.flush()
        os.fsync(stream.fileno())


def try_existing_402(*, root, response, body, unit, facts, market_cap, seller_cap,
                     slot, now, opening_ab, reserved_since_snapshot, record_sink, persist=True):
    """Return proof only for a fully eligible original quantity-one quote."""
    sku = body['sku']
    if body.get('qty') != 1 or type(opening_ab) is not int or type(reserved_since_snapshot) is not int:
        return None
    uid=unit.get('unit') or unit.get('id')
    floor=facts.get('floor')
    grade=unit.get('grade')
    price=None
    count=0
    verdict='trial_evidence_incomplete'
    digest=None
    posting=None
    try:
        flag=json.loads((root/STOCKOUT_FLAG).read_bytes())
        if flag.get('enabled') is not True:
            return None
        if (root/'supply-payment.json').exists() or any((root/'home-pay').glob('*/supply-payment.json')):
            return None
        snap=json.loads((root/STOCKOUT_STATE).read_bytes())
        at=snap['at']
        if (snap.get('ledger_complete') is not True or type(at) is not int or not 0<=now-at<=180
                or snap['policy_epoch']!=flag['started_at'] or snap['day']!=datetime.fromtimestamp(now,STOCKOUT_KST).date().isoformat()
                or type(snap['day_paid']) is not int or type(snap['day_sale_cost']) is not int):
            raise ValueError('incomplete same-day costs')
        payload=response.json()
        digest=hashlib.sha256(payload['quote'].encode()).hexdigest()
        persistence=root/STOCKOUT_COHORT
        allowed=[row for row in source_rows(persistence) if row.get('kind')=='authorized' and row.get('epoch')==flag['started_at']]
        window=[row for row in allowed if row['slot']==slot and row['sku']==sku]
        if any(row['quote_digest']==digest or row['unit']==uid for row in allowed):
            return None
        covered=set(snap.get('accounted_quote_digests',[]))
        reserved=sum(row['total_quote'] for row in allowed
                     if row['quote_digest'] not in covered and row['day']==snap['day'])
        proof=StockoutProof(sku=sku,unit=uid,grade=grade,market_cap=market_cap,economic_floor=floor,
                    configured_price=seller_cap, expires_at=unit.get('expires_at'),
                    opening_ab=opening_ab,window_exception_units=len(window),total_quote=payload['total'],
                    day_paid=snap['day_paid']+reserved+reserved_since_snapshot,day_sale_cost=snap['day_sale_cost'],
                    prior_gate='market_cap_only',normal_guards_pass=True,
                    floor_protection_proven=snap.get('phase_guard_verified') is True)
        scope=StockoutScope(**snap['scopes'].get(sku,{}))
        sales=[StockoutSale(**r) for r in snap['sale_rows'].get(sku,[])]
        posting=snap.get('posted_by_sku_grade',{}).get(sku,{}).get(grade)
        verdict, price, count=decide(proof,sales,scope,now,continuous_own_settlements=True)
        if verdict=='eligible_for_existing_payment':
            row={'kind':'authorized','day':snap['day'],'epoch':flag['started_at'],'at':now,
                 'slot':slot,'sku':sku,'unit':uid,'grade':grade,'quote_digest':digest,'total_quote':payload['total'],
                 'cost':unit['cost'],'floor':floor,'median':str(price),'samples':count,'posted':posting}
            if persist:
                _stockout_record(persistence,row)
            return row
    except (FileNotFoundError,OSError,ValueError,TypeError,KeyError,AttributeError):
        return None
    finally:
        if digest is not None and isinstance(uid,str):
            try:
                record_sink({'event':'purchase_stockout_trial','slot':slot,'sku':sku,'grade':grade,
                             'unit':hashlib.sha256(uid.encode()).hexdigest()[:12],'at':now,'quote_digest':digest,
                             'cost':unit.get('cost'),'floor':floor,'median':str(price) if price is not None else None,
                             'samples':count,'posted':posting,'decision':verdict})
            except (OSError,ValueError,TypeError):
                pass
    return None

import re
from types import SimpleNamespace

@dataclass(frozen=True)
class StockoutProspect:
    count: int
    units: frozenset


def stockout_trial_context(inventory, slot, now):
    if not isinstance(inventory,list) or any(not isinstance(row,dict) for row in inventory):
        return None
    counts={sku:0 for sku in STOCKOUT_PRIMARY}
    for row in inventory:
        sku=row.get('sku')
        if sku in counts and row.get('status','stock')=='stock' and row.get('grade') in ('A','B'):
            counts[sku]+=1
        elif (sku in counts and row.get('status','stock')=='stock'
              and row.get('grade') not in ('A','B','C')):
            counts[sku]+=1
    return {'opening_ab':counts,'slot':slot,'snapshot_floor':int(now),
            'regular':{},'authorized':{},'seen_tx':set()}


def _purchase_stockout_remember(trial, response, after, now):
    # All possibly paid regular amounts in this window consume headroom.
    # A candidate is also reserved durably by the same quote digest.
    checked=after if after is not None else response
    if checked.status_code!=402:
        return
    try:
        envelope=checked.json()
        token,total=envelope.get('quote'),envelope.get('total')
        if (not isinstance(token,str) or not token.startswith('q-') or type(total) is not int or total<=0):
            return
        if exact:=checked.extensions.get('r4_purchase_stockout_exact'):
            trial['authorized'][token]=exact
        else:
            trial['regular'].setdefault(token,total)
    except (ValueError,AttributeError,TypeError):
        return


def _purchase_stockout_confirm(trial, root, body, now):
    token=body.get('quote')
    tx=body.get('tx_hash')
    row=trial['authorized'].get(token)
    if not row or not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx):
        return
    if tx in trial['seen_tx']:
        return
    try:
        _stockout_record(root/STOCKOUT_COHORT,row | {'kind':'confirmation_attempt','tx_hash':tx.lower(),
                                                  'confirmation_at':now})
    except OSError:
        # The evidence producer can also recover the same digest from the
        # public receipt's transaction when the confirmation runs elsewhere.
        return
    trial['seen_tx'].add(tx)


def _purchase_stockout_candidate(response, body, units, decision, metadata, market_cap, owners, root, now, trial, audit):
    sku=body.get('sku')
    opening=trial['opening_ab'].get(sku)
    if opening!=0 or decision.unknown or not decision.blocked:
        return None
    if type(metadata.get('list_price')) is not int:
        return None
    try:
        payload=response.json()
        blocked={r['unit']:r for r in decision.blocked}
        proofs={}
        recorded_ahead=sum(trial['regular'].values())
        for unit in units:
            uid=unit.get('unit') or unit.get('id')
            key=sha256(uid.encode()).hexdigest()[:12]
            facts=blocked.get(key)
            if (not facts or unit['grade'] not in ('A','B') or not type(unit.get('expires_at')) is int
                    or unit['expires_at']<now+12*HOUR or not positive(facts.get('floor'))
                    or not market_cap < facts['floor'] <= metadata['list_price']):
                continue
            owner=owners.get((sku,unit['grade']))
            if not positive(owner):
                continue
            # A preview can schedule an unmodified new official quote, never
            # approve money or write an authorization for the original lot.
            single=body.get('qty')==1
            preview=response if single else SimpleNamespace(
                json=lambda:{**payload,'total':unit['cost']})
            proof=try_existing_402(root=root,response=preview,body={'sku':sku,'qty':1},
                                   unit=unit,facts=facts,market_cap=market_cap,seller_cap=owner,slot=trial['slot'],
                                   now=now,opening_ab=opening,reserved_since_snapshot=recorded_ahead,
                                   record_sink=audit if single else lambda _:None,persist=single)
            if proof:
                if single:
                    return proof,None
                proofs[key]=proof
        if proofs and body['qty']>1:
            return None,StockoutProspect(min(len(proofs),body['qty']-1),frozenset(proofs))
    except (ValueError,TypeError,AttributeError,KeyError):
        return None
    return None


# --- Mixed C lot for a primary SKU: one decision for every place that would reject it -------------
# 설계_혼합견적자율수락.md (12/07 21:20) with the 21:36 correction.  Off unless
# state/mixed-lot-autonomy.json is {"enabled": true}; off means every caller keeps its old answer.
import math as _mix_math
import os
from datetime import datetime as _mix_datetime, timedelta as _mix_timedelta, timezone as _mix_timezone

MIXED_LOT_MARKER = 'mixed-lot-autonomy.json'
MIXED_LOT_DECISIONS = 'mixed-lot-decisions.jsonl'
MIX_COVER_DEFAULT = 2.0
_MIX_KST = _mix_timezone(_mix_timedelta(hours=9))


def mixed_lot_split(units):
    """(ab, c) when every unit is well formed and both grades are present, else None."""
    if not isinstance(units, list) or not units:
        return None
    for u in units:
        if (not isinstance(u, dict) or u.get('grade') not in ('A', 'B', 'C')
                or not isinstance(u.get('unit') or u.get('id'), str)
                or type(u.get('cost')) is not int or u['cost'] <= 0
                or type(u.get('expires_at')) not in (int, float)):
            return None
    ab = [u for u in units if u['grade'] in ('A', 'B')]
    c = [u for u in units if u['grade'] == 'C']
    return (ab, c) if ab and c else None


def mixed_lot_key(sku, units):
    ids = sorted(str(u.get('unit') or u.get('id')) for u in units)
    return sha256((sku + '|' + ','.join(ids)).encode()).hexdigest()


def mixed_lot_c_loss(c_units, facts, c_held, now):
    """Expected loss of the C units: inside the sellable share -> cost - C median + fee, else full cost."""
    v_c, median_c = facts.get('v_c') or 0.0, facts.get('c_real_median')
    quota, per = None, []
    for u in sorted(c_units, key=lambda u: u['expires_at']):
        life_h = max(0.0, (u['expires_at'] - now) / 3600)
        if quota is None:
            quota = max(0, _mix_math.floor(v_c * life_h) - c_held)
        if quota > 0 and median_c is not None:
            per.append(max(0.0, u['cost'] - median_c + 0.01 * median_c + 210))
            quota -= 1
        else:
            per.append(float(u['cost']))
    return sum(per), per


def mixed_lot_decision(cover_h, facts, units, now, *, ab_held, c_held, recent_ab, accepted_today=0,
                       pending_c_loss=0):
    """Pure decision for one mixed lot. Returns (decision, reason, detail)."""
    split = mixed_lot_split(units)
    if split is None:
        return 'reject', 'not_a_valid_mixed_lot', {}
    ab, c = split
    v_ab, m_ab = facts.get('v_ab'), facts.get('m_ab')
    if v_ab is None:
        return 'reject', 'insufficient_history', {}
    if m_ab is None:
        return 'reject', 'margin_sample_below_5', {}
    loss, per = mixed_lot_c_loss(c, facts, c_held, now)
    detail = {'ab': len(ab), 'c': len(c), 'c_loss': round(loss), 'c_loss_units': [round(x) for x in per],
              'cover_h': cover_h, 'ab_held': ab_held, 'c_held': c_held, 'recent_ab': recent_ab}
    # rule_c_loss_48h counts accepts before facts.computed_at; pending_c_loss adds the accepts after it.
    opportunity = facts.get('opportunity_max_48h') or 0
    prior = (facts.get('rule_c_loss_48h') or 0) + pending_c_loss
    detail.update(gate_opportunity=round(opportunity), gate_rule_c_loss=round(prior),
                  gate_pending_c_loss=round(pending_c_loss))
    if not opportunity > prior + loss:
        return 'reject', 'gate_opportunity_not_above_c_loss', detail
    cover = ab_held / v_ab if v_ab > 0 else _mix_math.inf
    detail['cover'] = round(cover, 3) if cover != _mix_math.inf else None
    if not cover < cover_h:
        return 'reject', 'cover_not_below_H', detail
    need = max(0, _mix_math.ceil(v_ab * cover_h) - ab_held - recent_ab)
    value = m_ab * min(len(ab), need)
    detail.update(need_ab=need, value=round(value))
    if value <= 0:
        return 'reject', 'no_unfilled_need', detail
    if loss > value:
        return 'reject', 'c_loss_over_value', detail
    cap = _mix_math.ceil(24 * v_ab / max(1, len(ab))) + 1
    detail['daily_cap'] = cap
    if accepted_today >= cap:
        return 'reject', 'daily_cap', detail
    return 'accept', 'rule', detail


def _mixed_lot_read(root):
    """(decision rows, broken line count).  A torn or hand-edited line is skipped, never trusted, and counted
    so the decision record and the hourly producer can raise it (v3, M4/M4b)."""
    out, broken = [], 0
    try:
        with (Path(root) / MIXED_LOT_DECISIONS).open('rb') as stream:
            for raw in stream:
                if not raw.strip():
                    continue
                try:
                    row = json.loads(raw)
                except ValueError:
                    broken += 1
                    continue
                if not isinstance(row, dict) or row.get('event') != 'mixed_lot_decision':
                    continue
                if type(row.get('at')) not in (int, float):
                    broken += 1
                    continue
                out.append(row)
    except FileNotFoundError:
        pass
    return out, broken


def _mixed_lot_rows(root):
    return _mixed_lot_read(root)[0]


def _mixed_lot_append(path, record):
    """One decision line in one O_APPEND write.  If an earlier write was torn (no final newline) the new
    line starts on its own line, so a torn line can never swallow the next decision (v3, M4)."""
    data = (json.dumps(record, ensure_ascii=False) + '\n').encode('utf-8')
    fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o640)
    try:
        size = os.fstat(fd).st_size
        if size:
            with open(path, 'rb') as tail:
                tail.seek(size - 1)
                if tail.read(1) != b'\n':
                    data = b'\n' + data
        if os.write(fd, data) != len(data):
            raise OSError('mixed lot decision write was short')
    finally:
        os.close(fd)


def mixed_lot_live_accepts(rows):
    """Accept rows still standing: an accept followed by a void row of the same key no longer counts.
    An accept with no void yet (decided, quote not settled) still counts (v3, M1)."""
    live = []
    for row in rows:
        decision = row.get('decision')
        if decision == 'accept':
            live.append(row)
        elif decision == 'void':
            live = [r for r in live if r.get('key') != row.get('key')]
    return live


def mixed_lot_void(root, sku, unit_ids, now, slot, reason):
    """The quote of an accepted lot was not received by the economics gate (it or a tool inside it said no).
    Write one void row for that lot key so no limit counts it.  Only the latest row of the key decides."""
    try:
        ids = [str(u) for u in (unit_ids or ()) if isinstance(u, str) and u]
        if sku not in STOCKOUT_PRIMARY or not ids:
            return False
        root = Path(root)
        marker = read(root / MIXED_LOT_MARKER, {})
        if not isinstance(marker, dict) or marker.get('enabled') is not True:
            return False
        if not (root / MIXED_LOT_DECISIONS).exists():
            return False
        key = mixed_lot_key(sku, [{'unit': u} for u in ids])
        rows = _mixed_lot_rows(root)
        latest = next((r for r in reversed(rows) if r.get('key') == key), None)
        if latest is None or latest.get('decision') != 'accept':
            return False
        _mixed_lot_append(root / MIXED_LOT_DECISIONS, {
            'event': 'mixed_lot_decision', 'key': key, 'sku': sku, 'at': int(now), 'slot': slot,
            'decision': 'void', 'reason': reason, 'voids_at': latest.get('at')})
        return True
    except Exception:
        return False


def mixed_lot_settle(root, sku, raw, result, now, slot):
    """Economics gate outcome for a primary lot: a 402 keeps the accept; anything else voids it."""
    if result.status_code == 402 or sku not in STOCKOUT_PRIMARY:
        return False
    ids = ()
    try:
        if raw.status_code == 402:
            units = raw.json().get('units')
            if isinstance(units, list):
                ids = [u.get('unit') or u.get('id') for u in units if isinstance(u, dict)]
        else:
            ids = raw.extensions.get('r4_source_units') or ()
        try:
            error = result.json().get('error')
        except Exception:
            error = None
    except Exception:
        return False
    return mixed_lot_void(root, sku, ids, now, slot, 'economics_' + str(error or result.status_code))


def mixed_lot_pending_c_loss(rows, sku, since, exclude_key=None):
    """Expected C loss of this SKU's accepts at or after `since` (facts.computed_at), one per lot key.
    The snapshot's rule_c_loss_48h counts accepts before `since`, so the two never overlap."""
    total, seen = 0.0, {exclude_key}
    for row in mixed_lot_live_accepts(rows):
        key = row.get('key')
        if (row.get('sku') != sku or row.get('decision') != 'accept' or key in seen
                or type(row.get('at')) not in (int, float) or row['at'] < since):
            continue
        seen.add(key)
        loss = row.get('c_loss')
        total += loss if type(loss) in (int, float) and loss >= 0 else sum(
            u.get('cost', 0) for u in row.get('units', ()) if u.get('grade') == 'C')
    return total


def mixed_lot_gate(root, sku, units, now, slot=None):
    """True only when the marker is on and the one decision accepts this primary C-mixed lot.
    Every caller asks with the same units; the first answer for those units is reused for 15 minutes."""
    try:
        root = Path(root)
        if sku not in STOCKOUT_PRIMARY or mixed_lot_split(units) is None:
            return False
        marker = read(root / MIXED_LOT_MARKER, {})
        if not isinstance(marker, dict) or marker.get('enabled') is not True:
            return False
        now = int(now)
        key = mixed_lot_key(sku, units)
        rows, broken = _mixed_lot_read(root)
        for row in reversed(rows):
            if row.get('key') == key and 0 <= now - row.get('at', -10**9) <= 900:
                return row.get('decision') == 'accept'
        snap = read(root / STOCKOUT_STATE, {})
        facts = (snap.get('mix_facts') or {}).get(sku) if isinstance(snap, dict) else None
        record = {'event': 'mixed_lot_decision', 'key': key, 'sku': sku, 'at': now, 'slot': slot}
        decision, reason, detail = 'reject', None, {}
        if type(snap.get('at')) is not int or not 0 <= now - snap['at'] <= 180:
            reason = 'snapshot_stale'
        elif not isinstance(facts, dict) or type(facts.get('computed_at')) is not int or not 0 <= now - facts['computed_at'] <= 7200:
            reason = 'facts_stale'
        else:
            stock = read(root / 'stock.json', {})
            seen = stock.get('observed_at')
            if stock.get('source') != 'authenticated_inventory' or type(seen) is not int or not 0 <= now - seen <= 180:
                reason = 'inventory_stale'
            else:
                held = [u for u in (stock.get('units_by_sku') or {}).get(sku, ())
                        if isinstance(u, dict) and u.get('status', 'stock') == 'stock'
                        and type(u.get('expires_at')) in (int, float) and u['expires_at'] > now]
                ab_held = sum(u.get('grade') in ('A', 'B') for u in held)
                c_held = sum(u.get('grade') == 'C' for u in held)
                in_stock = {u.get('unit') for u in held}
                recent = sum(u.get('grade') in ('A', 'B') and type(u.get('supplied_at')) in (int, float)
                             and now - 3600 <= u['supplied_at'] <= now for u in held)
                day = _mix_datetime.fromtimestamp(now, _MIX_KST).date()
                accepted_today = 0
                for row in mixed_lot_live_accepts(rows):
                    if row.get('sku') != sku:
                        continue
                    if _mix_datetime.fromtimestamp(row.get('at', 0), _MIX_KST).date() == day:
                        accepted_today += 1
                    if 0 <= now - row.get('at', -10**9) <= 3600:
                        recent += sum(u.get('grade') in ('A', 'B') and u.get('unit') not in in_stock
                                      for u in row.get('units', ()))
                    if slot is not None and row.get('slot') == slot:
                        reason = 'one_per_window'
                if reason is None:
                    scope = (snap.get('scopes') or {}).get(sku) or {}
                    cover_h = scope.get('mix_cover_h', MIX_COVER_DEFAULT)
                    if type(cover_h) not in (int, float) or not 1.0 <= cover_h <= 4.0:
                        cover_h = MIX_COVER_DEFAULT
                    pending = mixed_lot_pending_c_loss(rows, sku, facts['computed_at'], key)
                    decision, reason, detail = mixed_lot_decision(
                        cover_h, facts, units, now, ab_held=ab_held, c_held=c_held, recent_ab=recent,
                        accepted_today=accepted_today, pending_c_loss=pending)
        if broken:
            record['ledger_broken_lines'] = broken
        record.update(decision=decision, reason=reason, **detail,
                      units=[{'unit': u.get('unit') or u.get('id'), 'grade': u['grade'], 'cost': u['cost'],
                              'expires_at': u['expires_at']} for u in units])
        _mixed_lot_append(root / MIXED_LOT_DECISIONS, record)
        return decision == 'accept'
    except Exception:
        return False
