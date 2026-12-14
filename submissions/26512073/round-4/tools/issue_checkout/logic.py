import json,time,math,hashlib,httpx

# Codex-assisted maintenance: preserve per-unit holds and recorded risk evidence.
import os, uuid, base64
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

STATE = 'business_holds_v2.json'
TEMP = STATE + '.tmp'
LOCK = STATE + '.lock'

@contextmanager
def hold_lock():
    try:
        stream = open(LOCK, 'x', encoding='utf-8')
    except FileExistsError:
        raise RuntimeError('hold_state_busy: inspect any stale lock; never release stock on a timer')
    try:
        with stream:
            stream.write('checkout issuance in progress')
        yield
    finally:
        os.unlink(LOCK)

def load_holds():
    if not os.path.exists(STATE):
        return {'version': 2, 'holds': []}
    with open(STATE, encoding='utf-8') as stream:
        state = json.load(stream)
    if not isinstance(state, dict) or state.get('version') != 2 or not isinstance(state.get('holds'), list):
        raise ValueError('corrupt_business_state')
    if any(not isinstance(h, dict) or not isinstance(h.get('unit'), str)
           or not h.get('unit') or not isinstance(h.get('status'), str) for h in state['holds']):
        raise ValueError('corrupt_business_hold')
    return state

def save_holds(state):
    with open(TEMP, 'w', encoding='utf-8') as stream:
        json.dump(state, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(TEMP, STATE)

def decimal_cost(value):
    if isinstance(value, bool):
        raise ValueError('invalid_cost')
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError('invalid_cost')
    return number

def risk_assessment(args, unit, now):
    evidence = args.get('near_expiry_evidence')
    if not isinstance(evidence, dict) or evidence.get('likely_unsold') is not True:
        return None
    if any(evidence.get(k) != unit.get(k) for k in ('unit', 'sku', 'expires_at', 'grade')):
        return None
    checked = evidence.get('observed_at')
    if type(checked) not in (int, float) or not math.isfinite(checked) or not 0 < checked <= now:
        return None
    reason = evidence.get('reason')
    if not isinstance(reason, str) or not reason.strip():
        return None
    # Re-read actual inventory at issuance; never substitute supplied expiry/cost.
    # Likelihood of going unsold is the agent's recorded judgment, not a proof.
    return dict(evidence, verified_at=now, remaining_hours=(unit['expires_at']-now)/3600)

def run(args, kit):
    with hold_lock():
        return _issue(args, kit)


def _issue(args,kit):
    def bad(e): return {"error":e}
    uid=args.get("unit")
    if isinstance(uid,dict): uid=uid.get("id") or uid.get("unit")
    sku=args.get("sku")
    if not isinstance(uid, str) or not uid: return bad('invalid_unit')
    state=load_holds()
    if any(h['unit']==uid for h in state['holds']):
        return bad('unit_has_checkout_reconcile_first')
    try:
        price=args.get("price"); extra=args.get("extra_cost",0); min_hours=args.get("min_hours",0)
        if isinstance(price,bool) or isinstance(extra,bool) or isinstance(min_hours,bool): return bad("invalid_economics")
        if type(price) is not int: return bad('invalid_economics')
        extra=decimal_cost(args['extra_cost']); min_hours=float(min_hours)
        if price<=0 or not math.isfinite(min_hours) or min_hours<0: return bad('invalid_economics')
        warranty=args.get('warranty_hours',0)
        if type(warranty) is not int or not 0<=warranty<=72: return bad('invalid_warranty')
    except Exception: return bad("invalid_economics")
    tok=kit.token("shop")
    h={"authorization":"Bearer "+tok}
    r=httpx.get(kit.market+"/api/inventory",headers=h,timeout=20)
    if r.status_code!=200: return bad("inventory_unavailable")
    data=r.json()
    units=data.get('units',[]) if isinstance(data,dict) else data if isinstance(data,list) else []
    if not isinstance(units,list): return bad('invalid_inventory')
    found=None
    for z in units:
        if not isinstance(z,dict): continue
        if str(z.get("id",z.get("unit")))==str(uid) and (not sku or z.get("sku")==sku): found=z; break
    if not found: return bad("unknown_or_mismatched_unit")
    identities={kit.name,kit.address('shop'),kit.shop_url}
    if any(found.get(k) is not None and found[k] not in identities for k in ('shop','owner')): return bad('not_owner')
    if sku and found.get("sku")!=sku: return bad("sku_mismatch")
    actual=found.get("sku"); cost=found.get("purchase_cost",found.get("cost"))
    try:
        cost=decimal_cost(cost)
        if not found.get('sku'): return bad('invalid_sku')
    except Exception: return bad("invalid_cost")
    now=int(time.time()); exp=found.get("expires_at")
    food=str(found.get("kind","")).lower() in ("food","식품") or found.get("category") in ("food","식품")
    if food:
        try: ex=float(exp)
        except Exception: return bad("expired_or_missing_expiry")
        if not math.isfinite(ex) or ex<=now: return bad("expired_or_missing_expiry")
        if ex-now<min_hours*3600: return bad("insufficient_shelf_life")
    if not food and found.get('kind')!='goods': return bad('unknown_product_kind')
    # extra_cost includes all verified non-sale costs beyond the purchase price.
    # The saved clearing card specifies seller fee floor(price*1%) plus 210.
    fee=price//100
    total=cost+extra+fee+210
    assessment=risk_assessment(args,found,now) if food else None
    if price<=total:
        if assessment is None: return bad('not_profitable_without_expiry_risk_evidence')
        if Decimal(price)*2<total: return bad('loss_exceeds_50_percent')
    payload={"id":uuid.uuid4().hex,"shop":kit.name,"shop_url":kit.shop_url,"item":actual,"price":price,"task":"sale-"+uuid.uuid4().hex,"currency":"credits","iat":now,"unit":uid,"warranty_hours":warranty}
    if found.get('cert') is not None: payload['cert']=found['cert']
    jwt=kit.sign_jwt(payload,"shop")
    if not isinstance(jwt,str) or not jwt: return bad("signing_failed")
    checkout_hash=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).rstrip(b'=').decode()
    hold={'hold_id':payload['id'],'checkout_hash':checkout_hash,'checkout_jwt':jwt,
          'unit':uid,'sku':actual,'status':'issued','price':price,'issued_at':now,
          'purchase_cost':str(cost),'extra_cost':str(extra),'seller_fee':fee,'sale_network_fee':210,
          'total_cost':str(total),'net_profit':str(Decimal(price)-total),
          'expiry_risk_assessment':assessment}
    state['holds'].append(hold)
    save_holds(state)
    return {'checkout_jwt':jwt,'status':'issued','price':price,'unit':uid,'sku':actual,
            'grade':found.get('grade'),'expires_at':exp,'total_cost':str(total),
            'net_profit':str(Decimal(price)-total)}
