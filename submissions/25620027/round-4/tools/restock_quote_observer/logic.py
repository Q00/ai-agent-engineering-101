import hashlib,json
from pathlib import Path

"""Measurement helpers embedded in the source candidates. No network or business state writes."""
import hashlib as _hashlib
import json as _json
import os as _os
import re as _re
import time as _time
from pathlib import Path as _Path
from uuid import uuid4 as _uuid4


def _audit_hash(value):
    if not isinstance(value,str) or not value:
        return None
    return _hashlib.sha256(value.encode()).hexdigest()[:32]


def _audit_reason(value):
    # Restrict codes to the vocabulary of local guards. Never store response bodies or raw messages.
    if isinstance(value,str) and _re.fullmatch(r"[a-z][a-z_0-9 ]{0,69}",value):
        return value.replace(" ","_")
    return "unclassified"


def _audit_sku(value):
    return value if isinstance(value,str) and _re.fullmatch(r"G[0-9a-fA-F]{8}",value) else None


def _audit_append(directory, event, **fields):
    try:
        line = _json.dumps(dict(v=1,event=event,recorded_ns=_time.time_ns(),**fields),
                           ensure_ascii=True,separators=(",",":")).encode() + b"\n"
        flags = _os.O_WRONLY | _os.O_APPEND | _os.O_CREAT | getattr(_os,"O_NOFOLLOW",0)
        fd = _os.open(_Path(directory)/"turn-decision-audit-v1.jsonl",flags,0o600)
        try:
            _os.write(fd,line)
        finally:
            _os.close(fd)
    except Exception:
        # Audit unavailability must never re-run or block a payment/issuance operation.
        pass



from contextvars import ContextVar as _ContextVar

_active_attempt = _ContextVar("r4_audit_buy",default=None)


def audit_wrap_quote(quote, root, slot, sku):
    def observed(body):
        if not isinstance(body,dict) or body.get("sku") != sku:
            return quote(body)
        frame = {"request":_uuid4().hex, "sku":_audit_sku(sku), "slot":slot,"quote":None}
        marker = _active_attempt.set(frame)
        try:
            _audit_append(root,"buy_request",request=frame["request"],slot=slot,sku=frame["sku"],
                          qty=body.get("qty") if type(body.get("qty")) is int else None)
            try:
                answer = quote(body)
            except Exception:
                _audit_append(root,"buy_gate",**{k:v for k,v in frame.items() if k != "effective_price"},
                              first_rejection="upstream_exception",unit_attribution=None)
                raise
            try:
                status=answer.status_code
                payload = answer.json() if status == 422 else {}
                reason = _audit_reason(payload.get("error")) if status == 422 and isinstance(payload,dict) else None
                prices = _effective_gate_fields(frame,answer,reason)
                _audit_append(root,"buy_gate",**{k:v for k,v in frame.items() if k != "effective_price"},
                              status=status,first_rejection=reason,
                              unit_attribution="lot_only" if reason else None,**prices)
            except Exception:
                pass
            return answer
        finally:
            _active_attempt.reset(marker)
    return observed


def _audit_quote(root,slot,request,observed):
    try:
        frame = _active_attempt.get()
        quote = observed["quote_hash"]
        if frame is not None:
            frame["quote"] = quote
        units = [{"unit":_audit_hash(u.get("unit")), "grade":u.get("grade") if u.get("grade") in ("A","B","C") else None,
                  "observed_price_result":_audit_reason(u.get("verdict"))} for u in observed["units"]]
        _audit_append(root,"market_402",request=frame["request"] if frame else None,slot=slot,
                      sku=_audit_sku(request.get("sku")),qty=observed["qty"],quote=quote,units=units)
    except Exception:
        pass


def _audit_receipt(root,slot,row,units):
    try:
        def unit_ids(items):
            return [_audit_hash(u if isinstance(u,str) else u.get("unit") or u.get("id"))
                    for u in items if isinstance(u,(str,dict))]
        actual=unit_ids(units or [])
        public=unit_ids(row.get("units") or [])
        proven=bool(actual and None not in actual and len(actual)==len(set(actual)) and sorted(actual)==sorted(public))
        _audit_append(root,"receipt",slot=slot,sku=_audit_sku(row.get("sku")),tx=_audit_hash(row.get("tx_hash")),
                      units=actual,public_units=public,seq=row.get("seq"),unit_match=proven)
    except Exception:
        pass



SERIES='supply-402-20261126.jsonl'


def quote_digest(value):
    return hashlib.sha256(value.encode()).hexdigest() if isinstance(value,str) and value else None


def payload_units(units):
    return [{'unit':u.get('unit') or u.get('id'),'grade':u.get('grade'),'cost':u.get('cost'),
             'expires_at':u.get('expires_at')} for u in units if isinstance(u,dict)]


def append(root,slot,kind,now,**details):
    path=root/SERIES
    try:
        slots=[]
        if path.is_file():
            with path.open() as fd:
                for line in fd:
                    try:row=json.loads(line)
                    except ValueError:continue
                    if row.get('kind')=='window':slots.append(row['slot'])
        if slot not in slots:
            if kind!='window' or len(set(slots))>=6:return
        elif kind=='window':
            return
        with path.open('a') as out:
            out.write(json.dumps(dict(slot=slot,kind=kind,at=now,**details),ensure_ascii=False)+'\n')
    except (OSError,TypeError,ValueError,KeyError):
        pass


def observe_response(root,slot,now,request,status,body):
    if not isinstance(body,dict):return
    if status==402 and 'sku' in request and body.get('quote'):
        append(root,slot,'quote',now,sku=request['sku'],qty=request.get('qty'),
               quote_hash=quote_digest(body['quote']),units=payload_units(body.get('units') or []),
               total=body.get('total'),goods=body.get('goods'))
    if 'quote' in request and 'tx_hash' in request:
        _audit_append(root,"confirmation_response",slot=slot,quote=quote_digest(request["quote"]),
                      tx=_audit_hash(request["tx_hash"]),status=status)
        append(root,slot,'confirmation',now,quote_hash=quote_digest(request['quote']),
               tx_hash=request['tx_hash'],status=status)


def delivered(root,slot,now,ledger_row,units):
    _audit_receipt(root,slot,ledger_row,units)
    append(root,slot,'delivered',now,sku=ledger_row['sku'],qty=ledger_row['qty'],seq=ledger_row['seq'],
           tx_hash=ledger_row['tx_hash'],total=ledger_row['total'],units=payload_units(units or []),
           public_unit_ids=ledger_row.get('units',[]))


def selling_verdicts(units,sku,catalog,rows,chain,now):
    table={}
    for row in rows:
        if not isinstance(row,dict) or row.get('sku')!=sku or type(row.get('price')) is not int or row['price']<=0:
            continue
        grade=row.get('grade')
        table[grade]=min(table.get(grade,row['price']),row['price'])
    bps,fee=chain.get('market_fee_bps'),chain.get('network_fee_credits')
    known_fees=type(bps) is int and 0<=bps<10000 and type(fee) is int and fee>=0
    fee=(fee+1)//2 if known_fees else None
    lot=len(units)
    result=[]
    for unit in units:
        if not isinstance(unit,dict):
            result.append({'verdict':'unknown_unit'})
            continue
        grade,cost,expiry=unit.get('grade'),unit.get('cost'),unit.get('expires_at')
        price=table.get(grade)
        gas=(205+lot-1)//lot
        out={'grade':grade,'cost':cost,'expires_at':expiry,'planned_sale_credits':price,
             'supply_gas_share_credits':gas,'unit':unit.get('unit') or unit.get('id'),
             'economic_floor_credits':None,'expected_net_credits':None}
        if grade not in ('A','B','C') or type(cost) is not int or cost<=0:
            verdict='unknown_unit'
        elif price is None:
            verdict='no_configured_sale_price'
        elif not known_fees:
            verdict='unknown_fees'
        elif not catalog:
            verdict='unknown_catalog'
        else:
            percentage=104 if catalog.get('kind')!='food' and grade=='B' else 102
            principal=((cost+gas)*percentage+99)//100+fee
            floor=(principal*10000+9999-bps)//(10000-bps)
            net=(price*(10000-bps))//10000-fee-cost-gas
            out.update(economic_floor_credits=floor,expected_net_credits=net)
            if catalog.get('kind')=='food' and (type(expiry) not in (int,float) or expiry<=now+1800):
                verdict='unsellable_life'
            elif price<floor or net<=0:
                verdict='under_economic_floor'
            else:
                verdict='eligible_at_configured_price'
        result.append({**out,'verdict':verdict})
    return result


# Read-only evidence for the existing buy_gate row. No trade decision uses it.
_PRICE_SOURCE_PINS = {'tools/shop_quote/logic.py': 'aa4a60bc9b8d851a11d92f2ed37345d2d14dbff13a1fdce40e7f74037755e9fd', 'tools/shop_checkout_pricing/logic.py': '6ac5f902d387790a8fc21efdcbead4f206d3b46144bf220b12090ee773b0c430', 'tools/shop_ordinary_price/logic.py': 'ffd9b521bd71dfa2779b8136dc9dc39f094605ff452b48446b69f04ba3af70c4', 'tools/shop_bargain/logic.py': 'dbcc0c3094d70a921a04d909a7d8d98773530fe7297c8874caf26b2609335839', 'tools/shop_live_disposal_price/logic.py': 'e74cd922d52e3e11dd01b865b31e87478ea0e86297e6bea980153f90ec607853', 'tools/strategy_flags/logic.py': 'fc40a13aecb8387bc85384feb7bc18cb72a7548972c2c00ca3a2de2395dd55cc', 'tools/restock_quote_economics/logic.py': '0e5f6063b5363bdf94c37166c4b57ccc57f3bb685a9b25e267028276e3da5fe2', 'tools/.deprecated/shop_quote@1/logic.py': 'ee879e414b8ea59cde52466fb93843f3988f4f3b210e5200b8ea3773aa8fbe5d', 'tools/.deprecated/shop_quote@2/logic.py': '6df340151e78317b9cad61afc2f5d5daf33c9c89733c76c20405421ec96108be', 'tools/.deprecated/shop_quote@3/logic.py': '2740ec1fa477afa30e1434ccfdc997d16db8aee6324c3096516101fcc4da219f', 'tools/.deprecated/shop_quote@4/logic.py': 'f2b4ca9d0059bd4069ed543a486b455a46e7a25f6a98822b4d16b7b788fc5270', 'tools/.deprecated/shop_quote@5/logic.py': '7bcab66e0fb23d11e72e073b2be26b148c1f3a310ba7232120a6a91d369a224e', 'tools/.deprecated/shop_quote@6/logic.py': '4bf6fc2e3a827f9b28516ffbf58d256e65621e36b306dd7ddc884c50b188c5c2', 'tools/.deprecated/shop_quote@7/logic.py': '543eed26bd1f43e3b39a7909ed1ac5bb8cd338d01d804e91a381988f7426e537', 'tools/.deprecated/shop_quote@8/logic.py': '7f6e381bd0e34259a679f7d165d5a0e44c825ec8359f03d6003a4d5c1caec970'}
_PRICE_MAIN_SKUS = frozenset(('Gab7c8b3d','G02f9f99c','G159be1f8','G82c2dc86',
                             'G045659e8','G6e208aec','G08f8a849','G5c96ee78'))


def _read_only_price_tools():
    import ast
    import runpy
    sources = {name: _Path(name).read_bytes() for name in _PRICE_SOURCE_PINS}
    if any(_hashlib.sha256(source).hexdigest() != _PRICE_SOURCE_PINS[name]
           for name, source in sources.items()):
        raise ValueError("pricing source pins differ")

    quote_path = 'tools/shop_quote/logic.py'
    tree = ast.parse(sources[quote_path])
    price = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'price')
    journal = [node for node in price.body if isinstance(node, ast.Try) and
               any(isinstance(part, ast.Constant) and part.value == 'price-decisions.jsonl'
                   for part in ast.walk(node))]
    if len(journal) != 1:
        raise ValueError("expected a price journal append")
    price.body.remove(journal[0])
    namespace = {'__file__':quote_path, '__name__':'r4_quote_audit'}
    exec(compile(tree, quote_path, 'exec'), namespace)
    return (
        namespace['price'],
        runpy.run_path('tools/shop_checkout_pricing/logic.py')['final_price'],
        runpy.run_path('tools/shop_bargain/logic.py')['decide'],
        runpy.run_path('tools/restock_quote_economics/logic.py')['floor_amount'],
    )


def _quote_unit(unit,sku):
    if not isinstance(unit,dict) or unit.get('sku',sku) != sku:
        return None
    explicit, legacy = unit.get('unit'), unit.get('id')
    uid = explicit or legacy
    if not isinstance(uid,str) or not uid or (explicit and legacy and explicit != legacy):
        return None
    return uid


def _official_unit_audit(root,now,sku,units,catalog,chain):
    keys = [_quote_unit(unit,sku) for unit in units]
    book = None
    policy = None
    if sku not in _PRICE_MAIN_SKUS:
        unavailable = 'outside_primary_ab'
    elif not isinstance(catalog,dict) or not catalog or catalog.get('sku',sku) != sku:
        unavailable = 'catalog_missing'
    elif (not isinstance(chain,dict) or type(chain.get('network_fee_credits')) is not int
          or chain['network_fee_credits'] < 0 or type(chain.get('market_fee_bps')) is not int
          or not 0 <= chain['market_fee_bps'] < 10000):
        unavailable = 'fee_inputs_missing'
    elif _Path(root).resolve() != _Path('state').resolve():
        unavailable = 'pricing_state_scope_mismatch'
    else:
        unavailable = None
        try:
            policy = _read_only_price_tools()
        except Exception:
            unavailable = 'official_pricer_unavailable'
        try:
            book = _json.loads((root/'prices.json').read_bytes())
        except (OSError, ValueError):
            pass

    result = []
    duplicate_keys = {uid for uid in keys if uid is not None and keys.count(uid) > 1}
    for index, (uid,unit) in enumerate(zip(keys,units)):
        grade = unit.get('grade') if isinstance(unit,dict) else None
        grade = grade if grade in ('A','B','C') else None
        row = {'unit':_audit_hash(uid),'unit_index':index,'grade':grade,
               'effective_issue_credits':None,'economic_floor_credits':None,'price_basis':None,
               'cost_credits':unit.get('cost') if isinstance(unit,dict) and type(unit.get('cost')) is int else None,
               'expires_at':unit.get('expires_at') if isinstance(unit,dict) and type(unit.get('expires_at')) in (int,float) else None}
        reason = unavailable
        if not uid:
            reason = 'unit_identity_missing'
        elif uid in duplicate_keys:
            reason = 'duplicate_unit_identity'
        elif grade not in ('A','B'):
            reason = 'outside_primary_ab'
        elif policy is not None:
            row['economic_floor_credits'] = policy[3](unit,catalog,chain,len(units))
            if row['economic_floor_credits'] is None:
                reason = 'economic_floor_inputs_missing'
            elif not isinstance(book,dict):
                reason = 'price_book_missing'
            else:
                row['price_basis'] = 'official_final_price_exact_grade_no_customer'
                quote, final_price, bargain, _ = policy
                offered = {**catalog,**unit,'unit':uid,'sku':sku,'status':'stock'}
                fees = {**chain,'now':now,'network_fee_credits':(chain['network_fee_credits']+1)//2}
                try:
                    outcome = final_price(offered,{'grade':grade},book,fees,quote,bargain,None,set())
                    value = outcome.get('price') if isinstance(outcome,dict) else None
                    if type(value) is int and 0 < value < 10**15 and outcome.get('grade_eligible') is not False:
                        row['effective_issue_credits'] = value
                        row['official_price_reference'] = _audit_reason(outcome.get('reference'))
                    else:
                        reason = 'official_price_unavailable'
                except Exception:
                    reason = 'official_price_calculation_failed'
        row['missing_reason'] = reason
        result.append(row)
    return result


def _retain_effective_quote(root,slot,now,request,payload,catalog,chain,digest):
    frame = _active_attempt.get()
    if not frame or frame['slot'] != slot or frame['sku'] != request.get('sku'):
        return
    # Multiple observations in one callback cannot be attributed to the final response.
    if 'effective_price' in frame:
        frame['effective_price'] = {'missing_reason':'ambiguous_quote_observation'}
        return
    frame['effective_price'] = {'missing_reason':'audit_calculation_failed'}
    try:
        units = payload.get('units')
        qty = request.get('qty')
        if (type(qty) is not int or not isinstance(units,list) or not units or len(units) != qty
                or type(now) is not int or not slot <= now <= slot + 180):
            frame['effective_price'] = {'missing_reason':'quote_scope_or_quantity_mismatch'}
            return
        records = _official_unit_audit(root,now,frame['sku'],units,catalog,chain)
        frame['effective_price'] = {'quote':digest,'quote_at':now,'units':records,
                                    'ids':tuple(_quote_unit(u,frame['sku']) for u in units),
                                    'total':payload.get('total') if type(payload.get('total')) is int else None}
    except Exception:
        pass


def _effective_gate_fields(frame,answer,reason):
    observation = frame.get('effective_price')
    if not observation or not observation.get('quote') or observation['quote'] != frame['quote']:
        missing = (observation or {}).get('missing_reason','no_matching_raw_quote')
        return {'effective_price_missing_reason':missing}
    units = observation['units']
    ids = observation['ids']
    extensions = getattr(answer,'extensions',{}) or {}
    source = extensions.get('r4_source_units')
    rejected = extensions.get('r4_rejected_units')
    exact = (bool(reason) and all(ids) and len(set(ids)) == len(ids)
             and isinstance(source,(list,tuple)) and tuple(source) == ids
             and isinstance(rejected,(list,tuple)) and all(isinstance(x,str) and x in ids for x in rejected)
             and len(set(rejected)) == len(rejected))
    for uid,row in zip(ids,units):
        row['first_rejection'] = reason if exact and uid in rejected else None
        row['lot_first_rejection'] = reason
        row['rejection_scope'] = ('unit' if exact and uid in rejected
                                  else 'lot_only' if reason else None)
    return {'effective_quote_at':observation['quote_at'],'effective_quote_total':observation['total'],
            'unit_price_evidence':units}


def observe_price(root,slot,now,request,payload,catalog,chain):
    quote=quote_digest(payload.get('quote'))
    sku=request.get('sku')
    if not quote or not isinstance(sku,str):
        return
    try:
        rows=json.loads((root/'owner-prices.json').read_bytes())
    except (OSError,ValueError):
        rows=[]
    if isinstance(rows,dict):rows=[rows]
    if not isinstance(rows,list):rows=[]
    units=payload.get('units')
    verdicts=selling_verdicts(units,sku,catalog,rows,chain,now) if isinstance(units,list) else []
    output={'slot':slot,'at':now,'sku':sku,'quote_hash':quote,'mode':'observe_only','qty':request.get('qty'),
            'units':verdicts,'unit_count_matches':len(verdicts)==request.get('qty')}
    _audit_quote(root,slot,request,output)
    _retain_effective_quote(root,slot,now,request,payload,catalog,chain,quote)
    with (root/'supply-402-price-eligibility.jsonl').open('a',encoding='utf-8') as out:
        out.write(json.dumps(output,ensure_ascii=False)+'\n')


def run(args,kit):
    return {'record_windows':6,'mode':'passive metadata'}
