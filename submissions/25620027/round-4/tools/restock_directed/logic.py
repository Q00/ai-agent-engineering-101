import base64,fcntl,json,os,re,runpy,time
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import httpx

ORDER=['Gab7c8b3d','Gf8d2e56a','G42d033fd','G35745411','G02f9f99c',
       'G159be1f8','Gdd41552f','G5c96ee78','G0d8316fb','G0459ac4e']
def isolated_payment_skus(root):
    # An unscoped or malformed journal cannot safely be assigned to a SKU.
    if (root/'supply-payment.json').is_file():
        return None
    skus=set()
    for path in (root/'home-pay').glob('*/supply-payment.json'):
        sku=path.parent.name
        try:
            pending=json.loads(path.read_bytes())
        except (OSError,ValueError):
            return None
        if (not re.fullmatch(r'G[0-9a-f]{8}',sku) or not isinstance(pending,dict)
                or pending.get('sku')!=sku or type(pending.get('total')) is not int
                or pending['total']<=0):
            return None
        skus.add(sku)
    return skus

def filter_disputed(skus,context,result):
    if not skus:
        return
    for lane in ('plan','confirmed','floor','regular','trial'):
        context[lane]=[pair for pair in context[lane] if pair[0] not in skus]
    for key in ('booked','demand'):
        for sku in skus:
            context.get(key,{}).pop(sku,None)
    brake=context['brake']
    if 'primary_ab' in brake:
        brake['primary_ab']=[row for row in brake['primary_ab'] if row['sku'] not in skus]
    if 'orders' in brake.get('long_stock',{}):
        brake['long_stock']['orders']=[pair for pair in brake['long_stock']['orders'] if pair[0] not in skus]
    result['plan']=[row for row in result.get('plan',[]) if row['sku'] not in skus]
    if 'demand_trials' in result:
        result['demand_trials']=list(context.get('demand',{}).values())
    result['isolated_pending_skus']=sorted(skus)
    context['blocked']=False

def owner_note(line):
    with Path('notes.md').open('a',encoding='utf-8') as out:
        out.write(chr(10)+line+chr(10))

def confirmation_audit(post,root,clock,notify=owner_note):
    quoted={}
    def captured(order):
        response=post(order)
        if response.status_code!=402:
            return response
        raw=response.content
        valid_json=True
        try:
            details=json.loads(raw)
        except (UnicodeError,ValueError):
            valid_json=False
            details=None
        sku=order.get('sku')
        if isinstance(sku,str) and re.fullmatch(r'G[0-9a-f]{8}',sku) and isinstance(details,dict):
            quote=details.get('quote')
            if isinstance(quote,str) and quote:
                quoted[quote]=sku
        token=order.get('quote')
        if not order.get('tx_hash') or token not in quoted:
            return response
        sku=quoted[token]
        scope=root/'home-pay'/sku
        if not valid_json:
            raw=json.dumps({'body_encoding':'base64','body':base64.b64encode(raw).decode()}).encode()
        stamp=int(clock()*1000000)
        while (scope/f'confirm-402-{stamp}.json').exists():
            stamp+=1
        name=f'confirm-402-{stamp}.json'
        try:
            with (scope/name).open('xb') as out:
                os.fchmod(out.fileno(),0o600)
                out.write(raw)
        except OSError:
            name='응답 파일 기록 실패'
        error=details.get('error') if isinstance(details,dict) else None
        compact=' '.join(str(error if error is not None else 'error_field_missing').split())[:200]
        try:
            notify(f'[주인 알림] 공급 결제 확인 402 · {sku} · error={compact} · {name}')
        except OSError:
            pass
        try:
            record_failure(scope, order, 402, details, clock())
        except OSError:
            pass
        return response
    return captured


def execute(args,kit,root,get,post,rpc,modules,clock=time.time,pause=time.sleep,
            floor_tool=None,reservation=None,supply=None,final_policy=None,observer=None,trial_tool=None):
    planning=runpy.run_path('tools/restock_window_plan/logic.py')['planning']
    fridge=runpy.run_path('tools/restock_fridge_trial/logic.py')
    coin,ledger,policy,price=modules
    def extras():
        base=policy['extras']()
        total=base['supply_total']
        def ordinary(*args):
            return [row for row in total(*args) if not fridge['exempted'](root,base['read'],row)]
        return {**base,'supply_total':ordinary}
    if args['op']!='calendar':
        modules=(coin,ledger,{**policy,'extras':extras},price)
    if args['op']=='buy':post=confirmation_audit(post,root,clock)
    raw_post=post
    inventory=None
    def captured(path):
        nonlocal inventory
        result=get(path)
        if path=='/api/inventory':inventory=result.get('units')
        return result
    result,context=planning(args,kit,root,captured,post,rpc,modules,clock,pause,floor_tool,reservation,supply,final_policy)
    if context is None:return result
    if observer and 'observe_price' in observer:
        send=post
        catalog={item['sku']:item for item in context['catalog']}
        def with_price_observation(body):
            response=send(body)
            if response.status_code==402 and 'sku' in body:
                try:
                    observer['observe_price'](root,context['slot'],int(clock()),body,response.json(),
                                              catalog.get(body['sku']),context['market'])
                except (OSError,TypeError,ValueError,KeyError,AttributeError):
                    pass
            return response
        post=with_price_observation
    isolated=isolated_payment_skus(root) if context['blocked'] else set()
    filter_disputed(isolated,context,result)
    veg=None
    if (root/'vegetable-ab-trial.json').is_file() and Path('tools/restock_veg_trial/logic.py').is_file():
        candidate=runpy.run_path('tools/restock_veg_trial/logic.py')
        if candidate['active'](root,clock()):
            veg=candidate
    if trial_tool and not context['blocked']:
        context.update(owner_name=kit.name,shop_url=kit.shop_url)
        try:
            demand=trial_tool['plan_live'](root,context,get,clock())
            if veg and isinstance(inventory,list):
                approved=veg['plan'](root,context,inventory,trial_tool,demand,clock())
                demand.update(approved)
                context['vegetable_trial']=set(approved)
        except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError):
            demand={}
        context.pop('owner_name');context.pop('shop_url')
        context.update(demand=demand,trial_tool=trial_tool)
        result['demand_trials']=list(demand.values())
    if (root/'c-prevention-active.json').is_file():
        if not isinstance(inventory,list):return {**result,'error':'inventory unavailable for C prevention'}
        guard=runpy.run_path('tools/restock_c_prevention/logic.py')
        post=guard['connect'](root,context,inventory,kit,clock(),post,clock,result)
    approved_veg=context.pop('vegetable_trial',set())
    filter_disputed(isolated,context,result)
    if approved_veg:
        post=veg['quote'](post,approved_veg&set(context.get('demand',{})))
    engine=runpy.run_path('tools/restock_window_buy/logic.py')
    fridge['filter_plan'](context,result)
    close=None
    try:
        flag=json.loads((root/'close-liquidation.json').read_bytes())
        if isinstance(flag,dict) and flag.get('enabled') is True:
            close=runpy.run_path('tools/shop_checkout_pricing/logic.py')
    except FileNotFoundError:
        pass
    if close and close['active'](flag,int(clock())):
        stamp=int(clock());stock={};sales={};complete=False
        bounds=[close['END']-24*3600,close['END']-6*3600,close['END']-3*3600,close['END']]
        next_bound=next((x for x in bounds if x>stamp),None)
        # Existing supply quote TTL is at most 120 s. Do not start a supply window
        # that could leave a newly accepted quote alive across a policy boundary.
        if next_bound is not None and context['end']+120>next_bound:
            return {**result,'liquidation_deferred':'window_quote_may_cross_phase_boundary'}
        if stamp>=close['END']-6*3600 and stamp<close['END']-3*3600:
            try:
                if not isinstance(inventory,list):raise ValueError('inventory unavailable')
                seen=set()
                for unit in inventory:
                    uid,sku=unit.get('unit'),unit.get('sku')
                    if not isinstance(uid,str) or not uid or uid in seen:raise ValueError('invalid inventory units')
                    seen.add(uid)
                    if unit.get('status','stock')=='stock' and (not unit.get('expires_at') or unit['expires_at']>stamp):
                        stock[sku]=stock.get(sku,0)+1
                for sku in close['PRIMARY']:stock.setdefault(sku,0)
                rows=context['ops']['history'](context['ledger'],get,stamp-86400)
                if (not isinstance(rows,list) or not rows or type(rows[-1].get('ts')) not in (int,float)
                        or rows[-1]['ts']<stamp-300
                        or any(type(row.get('seq')) is not int for row in rows)
                        or any(b['seq']!=a['seq']+1 for a,b in zip(rows,rows[1:]))):
                    raise ValueError('24h ledger missing, stale or non-contiguous')
                aliases={str(v).casefold().rstrip('/') for v in (kit.name,kit.shop_url,*context['basis'].get('aliases',())) if v}
                seen_units=set()
                for row in rows:
                    data=row.get('data') or {}
                    if row.get('round')!=4 or row.get('kind')!='settle' or not stamp-86400<=row.get('ts',0)<stamp:continue
                    if str(data.get('shop','')).casefold().rstrip('/') not in aliases:continue
                    if data.get('sealed') or not isinstance(data.get('sku'),str) or not isinstance(data.get('unit'),str):
                        raise ValueError('own settlement not resolved')
                    if data['unit'] in seen_units:raise ValueError('duplicate settlement unit')
                    seen_units.add(data['unit']);sales[data['sku']]=sales.get(data['sku'],0)+1
                for sku in close['PRIMARY']:sales.setdefault(sku,0)
                complete=True
            except (OSError,ValueError,TypeError,KeyError,AttributeError,httpx.HTTPError):
                stock={};sales={}
        context,result=close['filter_context'](context,result,flag,stamp,stock,sales,complete)
        context['liquidation']={'flag':flag,'stock':stock,'sales':sales,'complete':complete,'start_receipts':len(context['receipts']),'target_skus':set(result.get('qualified_owner_stock',{}))}
        bounds=[close['END']-24*3600,close['END']-6*3600,close['END']-3*3600,close['END']]
        next_bound=next((x for x in bounds if x>stamp),None)
        if next_bound is not None:context['end']=min(context['end'],next_bound)
    normal=engine['buy_window'](result,root,get,post,kit,clock,pause,floor_tool,reservation,supply,final_policy,observer,**context)
    if close and close['active'](flag,int(clock())) and int(clock())>=close['END']-24*3600:
        normal['appliance_trials']={'skipped':'close_liquidation_nonprimary'}
    else:
        normal['appliance_trials']=fridge['attempt'](normal,context,root,get,raw_post,rpc,kit,observer,clock,pause)
    return normal

def run(args,kit):
    if args.get('op') not in ('buy','plan','calendar','confirm_sent'):return {'error':'expected buy, plan or calendar'}
    root=Path('state')
    confirm_only = args['op']=='confirm_sent'
    gate = nullcontext(None) if confirm_only else (root/'home-stock.lock').open('a')
    with gate as lock,httpx.Client(
            base_url=kit.market,timeout=5,follow_redirects=False,trust_env=False) as client:
        try:
            if lock is not None:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return {'error':'busy'}
        auth={'Authorization':'Bearer '+kit.token('shop')}
        def get(path):
            r=client.get(path,headers=auth if path=='/api/inventory' else None)
            r.raise_for_status();return r.json()
        def post(body):return client.post('/api/supply',json=body,headers=auth)
        if args['op']=='confirm_sent':
            return confirm_sent(root, kit, get, post)
        names=('market_coin','supply_ledger','restock_stock_policy','shop_quote')
        coin,ledger,policy,pricer=[runpy.run_path('tools/'+n+'/logic.py') for n in names]
        floor=runpy.run_path('tools/restock_core_floor/logic.py')
        reservation=runpy.run_path('tools/shop_reserved_orders/logic.py')
        supply=runpy.run_path('tools/restock_booked_supply/logic.py')
        final_policy=runpy.run_path('tools/restock_final_policy/logic.py')
        observer=runpy.run_path('tools/restock_quote_observer/logic.py')
        trial_tool=runpy.run_path('tools/restock_demand_trial/logic.py')
        return execute(args,kit,root,get,post,client.post,(coin,ledger,policy,pricer['price']),
                       floor_tool=floor,reservation=reservation,supply=supply,final_policy=final_policy,observer=observer,trial_tool=trial_tool)


def confirm_sent(root, kit, get, post, clock=time.time):
    due = retry_at(root)
    if due is None or due[0] > clock():
        return {'confirmation': 'not_due'}
    def send(body):
        response = post(body)
        try:
            details = response.json()
        except ValueError:
            details = None
        return response.status_code, details

    def observed(record):
        history = runpy.run_path('tools/supply_ledger/logic.py')['history']
        shops = {str(kit.name).casefold().rstrip('/'), str(kit.shop_url).casefold().rstrip('/')}
        try:
            for batch, _, _ in history(get, record['deadline'] - 3600):
                for event in batch:
                    row = event.get('data') or {}
                    if (event.get('kind') == 'join' and str(row.get('name','')).casefold() == str(kit.name).casefold()
                            and isinstance(row.get('url'), str)):
                        shops.add(row['url'].casefold().rstrip('/'))
                    if ledger_matches(event, record, shops):
                        return True
        except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError):
            pass
        return False

    try:
        return {'confirmation': advance(due[1], clock, send, observed)}
    except (OSError, httpx.HTTPError):
        return {'confirmation': 'interrupted'}

"""Plan retries for a sent wholesale quote without invoking any payment path."""

import fcntl
import json
import os
import re
from tempfile import NamedTemporaryFile

RETRY_DELAYS = (10, 30, 60, 120, 300)
LEDGER_DELAYS = (5, 15, 30, 60)
QUOTE_KEEP_SECONDS = 6 * 3600
NOT_ON_CHAIN = re.compile(
    r"^(?:that transfer does not pay this quote:\s*)?"
    r"(?:the transaction is )?not on chain[.!]?$",
    re.IGNORECASE,
)
TX_HASH = re.compile(r"0x[0-9a-fA-F]{64}")
SKU = re.compile(r"G[0-9a-f]{8}")
PAYMENT_FILE = "supply-payment.json"
RETRY_FILE = "supply-confirmation-retry.json"


def not_on_chain(status, body):
    if status != 402 or not isinstance(body, dict):
        return False
    error = body.get("error")
    return isinstance(error, str) and NOT_ON_CHAIN.fullmatch(error.strip()) is not None


def start(record, status, body, now):
    """Plan confirmation for an existing transfer within the market retention time."""
    quote, tx_hash = record.get("quote"), record.get("tx_hash")
    deadline = record.get("deadline")
    if (
        not not_on_chain(status, body)
        or not isinstance(quote, str)
        or not quote.startswith("q-")
        or not isinstance(tx_hash, str)
        or TX_HASH.fullmatch(tx_hash) is None
        or type(deadline) not in (int, float)
        or now + RETRY_DELAYS[0] > deadline + QUOTE_KEEP_SECONDS
    ):
        return None
    return {
        "quote": quote,
        "tx_hash": tx_hash,
        "attempts": 0,
        "due_at": now + RETRY_DELAYS[0],
        "last_confirmation_at": deadline + QUOTE_KEEP_SECONDS,
    }


def due_request(record, plan, now):
    """Read under the existing per-SKU payment lock; keep that lock through the call."""
    if (
        plan["attempts"] >= len(RETRY_DELAYS)
        or now < plan["due_at"]
        or now > plan["last_confirmation_at"]
        or (record.get("quote"), record.get("tx_hash")) != (plan["quote"], plan["tx_hash"])
    ):
        return None
    return {"quote": plan["quote"], "tx_hash": plan["tx_hash"]}


def next_retry(plan, status, body, now):
    """Keep retrying only the same explicit 402 after a completed check."""
    attempts = plan["attempts"] + 1
    if attempts >= len(RETRY_DELAYS) or not not_on_chain(status, body):
        return None
    due_at = now + RETRY_DELAYS[attempts]
    if due_at > plan["last_confirmation_at"]:
        return None
    return {
        **plan,
        "attempts": attempts,
        "due_at": due_at,
    }


def unit_ids(units):
    if not isinstance(units, list) or not units:
        return None
    if any(not isinstance(unit, dict) or not isinstance(unit.get("unit"), str) for unit in units):
        return None
    names = {unit["unit"] for unit in units}
    return names if len(names) == len(units) else None


def ledger_matches(event, record, own_shops):
    if event.get("round") != 4 or event.get("kind") != "supply":
        return False
    row = event.get("data")
    if not isinstance(row, dict):
        return False
    units = row.get("units")
    expected_units = unit_ids(record.get("units"))
    return (
        isinstance(units, list)
        and expected_units is not None
        and all(isinstance(unit, str) for unit in units)
        and set(units) == expected_units
        and len(units) == row.get("qty") == len(expected_units)
        and str(row.get("shop", "")).casefold().rstrip("/") in own_shops
        and row.get("sku") == record.get("sku")
        and row.get("tx_hash") == record.get("tx_hash")
        and row.get("total") == record.get("total")
    )


def confirm_due(record, plan, clock, post_confirmation, already_in_ledger):
    """Run one due confirmation under the existing lock without releasing the hold."""
    request = due_request(record, plan, clock())
    if request is None:
        return "not_due_or_hold_changed", plan
    status, body = post_confirmation(request)
    if status == 200 and isinstance(body, dict):
        expected_units = unit_ids(record.get("units"))
        expected_total = record.get("total")
        if (
            expected_units is not None
            and type(expected_total) is int
            and expected_total > 0
            and body.get("total") == expected_total
            and unit_ids(body.get("units")) == expected_units
        ):
            return ("confirmed" if already_in_ledger(record) else "ledger_wait"), None
    if status == 409:
        return ("confirmed" if already_in_ledger(record) else "ledger_wait"), None
    following = next_retry(plan, status, body, clock())
    return ("retry_due", following) if following else ("hold_for_reconciliation", None)


def read_record(path):
    try:
        value = json.loads(path.read_bytes())
    except (FileNotFoundError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write_record(path, value):
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.stem}-", delete=False
    ) as output:
        draft = path.with_name(os.path.basename(output.name))
        try:
            json.dump(value, output)
            output.flush()
            os.fsync(output.fileno())
            os.replace(draft, path)
        finally:
            draft.unlink(missing_ok=True)


def record_failure(scope, request, status, body, now):
    """Called by the original confirmation wrapper while the payment lock is held."""
    record = read_record(scope / PAYMENT_FILE)
    if record is None or not SKU.fullmatch(scope.name):
        return False
    if record.get("sku") != scope.name or request != {
        "quote": record.get("quote"),
        "tx_hash": record.get("tx_hash"),
    }:
        return False
    plan = start(record, status, body, now)
    path = scope / RETRY_FILE
    # Never restart a plan for a payment whose earlier attempt already had a result.
    prior = read_record(path)
    if plan is None or (prior is not None and prior.get("quote") == plan["quote"]):
        return False
    write_record(path, plan)
    return True


def retry_at(state):
    due = []
    for path in (state / "home-pay").glob(f"*/{RETRY_FILE}"):
        plan = read_record(path)
        if not plan or plan.get("disposition") or not (path.parent / PAYMENT_FILE).is_file():
            continue
        stamp = plan.get("due_at")
        if type(stamp) in (int, float):
            due.append((stamp, path.parent))
    return min(due, default=None)


def advance(scope, clock, post_confirmation, already_in_ledger):
    """Advance the durable plan once. Hold the existing SKU lock only for this call."""
    path = scope / RETRY_FILE
    payment = scope / PAYMENT_FILE
    with (scope / "supply-payment.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "busy"
        plan, record = read_record(path), read_record(payment)
        if not plan or not record or plan.get("disposition"):
            return "inactive"
        if (record.get("quote"), record.get("tx_hash")) != (plan.get("quote"), plan.get("tx_hash")):
            write_record(path, {**plan, "disposition": "hold_changed"})
            return "hold_changed"
        if clock() < plan["due_at"]:
            return "not_due"
        if plan.get("awaiting_close"):
            verdict, next_plan = ("confirmed", None) if already_in_ledger(record) else ("ledger_wait", None)
        elif "ledger_attempts" in plan:
            if already_in_ledger(record):
                verdict, next_plan = "confirmed", None
            else:
                count = plan["ledger_attempts"] + 1
                if count < len(LEDGER_DELAYS):
                    write_record(path, {**plan, "ledger_attempts": count, "due_at": clock()+LEDGER_DELAYS[count]})
                    return "ledger_wait"
                verdict, next_plan = "hold_for_reconciliation", None
        elif plan.get("in_flight"):
            next_plan = None
            verdict = "confirmed" if already_in_ledger(record) else "ledger_wait"
        elif clock() > plan["last_confirmation_at"]:
            verdict, next_plan = "hold_for_reconciliation", None
        else:
            # Checkpoint before the HTTP request so an interrupted process cannot start a new plan.
            write_record(path, {**plan, "in_flight": True})
            try:
                verdict, next_plan = confirm_due(record, plan, clock, post_confirmation, already_in_ledger)
            except (OSError, httpx.RequestError):
                verdict, next_plan = "ledger_wait", None
        if verdict == "ledger_wait":
            write_record(path, {**plan, "awaiting_close": False, "ledger_attempts": 0, "due_at": clock()+LEDGER_DELAYS[0]})
            return verdict
        if next_plan is not None and verdict == "retry_due":
            write_record(path, next_plan)
            return verdict
        if verdict == "confirmed":
            # Take the shared lock only while closing the original payment.
            with (scope.parent.parent / "home-stock.lock").open("a") as shared:
                try:
                    fcntl.flock(shared, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    write_record(path, {**plan, "awaiting_close": True, "due_at": clock()+5})
                    return "close_busy"
                archive = scope / f"supply-confirmed-{plan['tx_hash'][2:]}.json"
                if archive.exists():
                    verdict = "hold_for_reconciliation"
                else:
                    payment.rename(archive)
                write_record(path, {**plan, "disposition": verdict})
                return verdict
        write_record(path, {**plan, "disposition": verdict})
        return verdict
