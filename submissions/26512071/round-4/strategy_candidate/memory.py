"""Offline reference evidence, not authentication or a financial journal.
No I/O. All identifiers are supplied by a future verified adapter, never inferred.
"""
import copy
import json

BIND = ('shop', 'order', 'unit', 'sku', 'checkout_hash', 'role', 'amount', 'currency', 'conditions')
STATES = {'QUOTED', 'AGREED', 'PAYMENT_PENDING', 'UNKNOWN', 'REFUSED', 'SETTLED', 'INQUIRY'}
FIELDS = set(BIND) | {'source_ref','status','event_time','observed_time','binding_ref',
                      'settlement_ref','reserved_total','genuinely_inflight'}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def integer(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError('invalid integer: '+name)
    return value


def conditions(value):
    if not isinstance(value,dict) or set(value)!={'grade','certificate','warranty','life'}:
        raise ValueError('exact grade/certificate/warranty/remaining-life conditions required')
    for k in ('grade','certificate'):
        if not isinstance(value[k],str) or not value[k]:
            raise ValueError('unknown '+k)
    integer(value['warranty'],'warranty seconds')
    integer(value['life'],'remaining life seconds')
    return value


def validate(row):
    if not isinstance(row, dict) or set(row) != FIELDS:
        raise ValueError('corrupt/incomplete evidence schema')
    for k in ('source_ref','shop','order','unit','sku','checkout_hash'):
        if not isinstance(row[k], str) or not row[k]:
            raise ValueError('missing exact identifier: '+k)
    if row['currency'] != 'credits' or row['role'] not in {'seller','procurement','buyer'}:
        raise ValueError('unsupported unit/role')
    if row['status'] not in STATES or not isinstance(row['conditions'], dict):
        raise ValueError('invalid status/conditions')
    conditions(row['conditions'])
    canonical(row)
    for k in ('event_time','observed_time','amount','reserved_total'):
        integer(row[k], k)
    if row['observed_time'] < row['event_time'] or type(row['genuinely_inflight']) is not bool:
        raise ValueError('invalid observation/flight')
    for k in ('binding_ref','settlement_ref'):
        if row[k] is not None and (not isinstance(row[k],str) or not row[k]):
            raise ValueError('invalid '+k)
    if row['status'] == 'SETTLED' and (not row['binding_ref'] or not row['settlement_ref']):
        raise ValueError('settlement requires exact authority and result references')
    if row['status'] in {'PAYMENT_PENDING','UNKNOWN'} and row['role'] != 'seller' and row['reserved_total'] < row['amount']:
        raise ValueError('payment reserve below principal')


def key(row):
    return canonical([row[k] for k in BIND])


def ingest(state, events):
    if not isinstance(state,list) or not isinstance(events,list):
        raise ValueError('state/events must be arrays; absent state is not auto-recreated')
    by_ref = {}
    for row in state + events:
        validate(row)
        ref = row['source_ref']
        if ref in by_ref and by_ref[ref] != row:
            raise ValueError('immutable source conflict: '+ref)
        by_ref[ref] = copy.deepcopy(row)
    rows = sorted(by_ref.values(), key=lambda r:r['source_ref'])
    result_bindings = {}
    terminal_results = {}
    authorities = {}
    for row in rows:
        # A checkout/unit authority may not mutate price/terms under a new
        # source ID. Inquiry observations are not checkout authorities.
        if row['status'] != 'INQUIRY':
            authority_id = (row['shop'],row['order'],row['unit'],row['checkout_hash'])
            binding = key(row)
            if authority_id in authorities and authorities[authority_id] != binding:
                raise ValueError('immutable checkout authority conflict')
            authorities[authority_id] = binding
    for row in rows:
        if row['status'] == 'SETTLED':
            authority = by_ref.get(row['binding_ref'])
            if not authority or authority['status'] not in {'AGREED','PAYMENT_PENDING','UNKNOWN'} or key(authority) != key(row):
                raise ValueError('settlement exact binding mismatch')
            if max(authority['event_time'],authority['observed_time']) > row['observed_time']:
                raise ValueError('settlement precedes authority observation')
            binding = key(row)
            if binding in terminal_results and terminal_results[binding] != row['settlement_ref']:
                raise ValueError('distinct settlement results for one authority; reconciliation required')
            terminal_results[binding] = row['settlement_ref']
            if row['settlement_ref'] in result_bindings and result_bindings[row['settlement_ref']] != binding:
                raise ValueError('one settlement result bound to different transaction')
            result_bindings[row['settlement_ref']] = binding
    return rows


def view(state, as_of):
    integer(as_of, 'as_of')
    state = ingest(state, [])
    rows = [r for r in state if max(r['event_time'],r['observed_time']) <= as_of]
    groups = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    paid, unresolved, inquiries = [], [], []
    for group in groups.values():
        # Terminal payment evidence dominates stale quotes. UNKNOWN is sticky;
        # REFUSED/cancel/timeout never discharges an already-issued payment.
        settled = [r for r in group if r['status']=='SETTLED' and any(a['source_ref']==r['binding_ref'] for a in rows)]
        pending = [r for r in group if r['status'] in {'PAYMENT_PENDING','UNKNOWN'}]
        if settled:
            paid.append(min(settled,key=lambda r:r['source_ref']))
        elif pending:
            chosen = min(pending,key=lambda r:(r['status']!='UNKNOWN',r['source_ref']))
            chosen = dict(chosen, reserved_total=max(r['reserved_total'] for r in pending))
            unresolved.append(chosen)
        inquiries.extend(r for r in group if r['status']=='INQUIRY')
    return dict(paid=sorted(paid,key=key), unresolved=sorted(unresolved,key=key),
                inquiries=sorted(inquiries,key=lambda r:r['source_ref']),
                source_refs=sorted(r['source_ref'] for r in rows))
