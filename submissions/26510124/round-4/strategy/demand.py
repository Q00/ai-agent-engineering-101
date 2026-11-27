"""Keep observed requests separate from payment authorization and stock ownership."""
import json
from pathlib import Path
import time
from strategy.sales_first import food_priority


def record_request(root, event, source):
    if event.kind != 'a2a' or not isinstance(source, str) or not source.startswith('https://'):
        return
    data = event.data if isinstance(event.data, dict) else {}
    skus = data.get('acceptable', [])
    skus = skus if isinstance(skus, list) else []
    skus = [*skus, data.get('sku'), data.get('item')]
    skus = sorted({s for s in skus if isinstance(s, str) and 0 < len(s) <= 100})[:32]
    if not skus: return  # Natural-language requests are interpreted by the agent.
    path = Path(root) / '.local/customer-demand.json'
    try:
        rows = json.loads(path.read_text())
        if not isinstance(rows, list): return
    except FileNotFoundError: rows = []
    except (OSError, ValueError): return  # A damaged cache must not prevent customer replies.
    now = time.time()
    rows = [r for r in rows if isinstance(r, dict) and type(r.get('at')) in (int, float)
            and 0 <= now - r['at'] <= 3600 and r.get('event_id') != event.id]
    rows.extend({'event_id': event.id, 'sku': sku, 'kind': 'customer_request', 'at': now,
                 'source': source} for sku in skus)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp'); temp.write_text(json.dumps(rows[-256:])); temp.replace(path)


def observed_demand(root, saved, data):
    rows = list(data.get('demand_signals') or [])
    from strategy.reactive import demand_signals
    from strategy.buy_plan import enabled, signals
    rows.extend(signals(root,time.time()) if enabled(root) else demand_signals(root,time.time(),data.get('catalog',{})))
    try:
        path = Path(root) / '.local/customer-demand.json'
        if path.stat().st_size <= 200_000: rows.extend(json.loads(path.read_text()))
    except (OSError, ValueError, TypeError): pass
    # A partial recent ledger suffices for positive demand evidence, never for
    # asserting that there are no liabilities or prior purchases.
    ledger = saved['raw'].get('ledger', [])
    if isinstance(ledger, list):
        for entry in ledger:
            if not isinstance(entry, dict) or entry.get('round') != 4 or entry.get('kind') != 'settle': continue
            detail = entry.get('data', {})
            if not isinstance(detail, dict) or detail.get('sealed') or not isinstance(detail.get('sku'), str): continue
            if type(entry.get('seq')) is not int: continue
            at = entry.get('ts')
            if type(at) not in (int, float): continue
            offset = data.get('market_clock', {}).get('local_minus_market_seconds', 0)
            rows.append({'event_id': 'ledger:' + str(entry['seq']), 'sku': detail['sku'],
                         'kind': 'public_sale', 'at': at + offset, 'source': data['source'] + '/api/ledger'})
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict): continue
        if (not isinstance(row.get('event_id'), str) or not row['event_id']
                or row.get('kind') not in ('customer_request', 'public_sale')
                or not isinstance(row.get('sku'), str) or type(row.get('at')) not in (int, float)
                or not str(row.get('source', '')).startswith('https://')): continue
        key = (row['event_id'], row['sku'])
        if key not in seen:
            seen.add(key); result.append(row)
    # A large public ledger must not push our own customer requests out of context.
    return sorted(result, key=lambda r: (r['kind'] != 'customer_request', -r['at']))[:256]


def quote_candidates(data, now, cfg=None):
    if not isinstance(data, dict): return []
    from strategy.validation_batch import eligible
    batch=data.get('validation_batch',{})
    candidates = {}
    for row in sorted(data.get('demand_signals', []), key=lambda r: (
            -r.get('request_count',0) if r.get('reactive') else 0,
            r.get('kind') != 'customer_request',
            -food_priority(data.get('catalog', {}).get(r.get('sku'), {}), cfg or {}),
            -r.get('at', 0))):
        try:
            if not 0 <= now - row['at'] <= (21600 if row.get('reactive') else 3600): continue
            sku = row['sku']; item = data['catalog'][sku]
            if item.get('kind') not in ('goods', 'food'): continue
            held=sum(u.get('sku')==sku for u in data.get('units',[]))
            if batch.get('enabled'):
                if not eligible(batch,sku) or held>=batch['max_units_per_sku']:continue
            elif held:continue
            candidates.setdefault(sku, {'sku': sku, 'kind': item['kind'], 'name': item.get('name'),
                'list_price_reference': item.get('list_price'), 'max_quote_qty': 1,
                'demand_event': row['event_id'], 'payment_authorized': False,
                'repeat_requests':row.get('request_count',0) if row.get('reactive') else 0,
                'next': 'Fetch a no-payment supply quote; evaluate actual cost, fees, grade, expiry and net profit.'})
        except (KeyError, TypeError): continue
    return list(candidates.values())[:8]


DEMAND_GUIDE = """Zero stock must not erase the catalog. The harness restores raw.catalog by SKU and
The demand role maps direct inquiries to catalog SKUs. Two distinct inquiry threads in six hours
create reactive demand priority, ahead of fixed rice/egg preferences. They are not verified buyers,
orders or payment authorization. Quote one unit at the next market-clock window, evaluate actual
profit/fees/conditions, and pay only through existing gates. Confirmed purchased stock triggers marketing.
captures structured customer acceptable/SKU requests as demand only, never payment authorization.
Read current ledger-card contracts; forge a read-only recent-ledger reader (current API uses
/api/ledger?after=-500), save returned rows under evidence_raw.json raw.ledger with the same snapshot
timestamp, or merge genuine public_sale signals into evidence.json. Category /api/demand is not sales.
quote_candidates are real requested/sold SKUs that may be quoted WITHOUT wallet permission, even
while preparation is incomplete. Forge a separate quote-only tool with identity shop, wallet=[];
request {sku,qty:1} per the wholesale card, accept 402 quote, persist the full quote and observed_at.
No kit.pay and no confirmation in that tool. If 429, use opens_at/wait and refresh near the window.
Do not require a cost/profit estimate before fetching the quote that supplies its cost. After the
quote, write catalog[sku].unit_cost_credits from actual unit cost and a conservative positive
expected_net_profit_credits from a sourced plausible sale price minus fees, gas, holding and risk.
Only then can a SKU become a paid purchase target. list_price is not wholesale cost or proven demand.
Keep the SAME quote for validated payment; quote.total includes goods+storage+forum_fees. Zero forum
fees on one quote do not prove no debt: another outstanding quote may carry the debt. Do not request
multiple concurrent lots; expire/reconcile an earlier quote before replacing it. Never treat a
quote-only response as bought stock. Follow current sales_first phase and initial_stock/all-in caps.
"""
