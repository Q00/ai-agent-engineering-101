"""Read-only handoff of normalized observations and an already obtained quote.

No market requests, signing, payment, or generated-tool installation lives here.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path


def saved_quote(root, data, chain):
    try:
        path = Path(root) / 'state/shop/supply_quote.json'
        if path.stat().st_size > 100_000: return None
        record = json.loads(path.read_text())
        q, at = record['response'], record['observed_at']
        if record['status'] != 'quoted' or record.get('http_status') != 402: return None
        ttl = q['expires_in']
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in (at, ttl)):
            return None
        if at < 0 or not 0 < ttl <= 120: return None
        qty = record['qty']; sku = record['sku']; units = q['units']
        if type(qty) is not int or qty < 1 or not isinstance(sku, str): return None
        if not isinstance(units, list) or len(units) != qty: return None
        # Preserve an otherwise valid quote even when its quality must be rejected.
        # Payment admission independently checks every actual unit.
        if any(not isinstance(u,dict) or u.get('sku') != sku
               or type(u.get('cost')) is not int or u['cost'] <= 0 for u in units): return None
        if any(type(q.get(k)) is not int or q[k] < 0 for k in ('goods', 'storage', 'forum_fees', 'total')):
            return None
        if (q['total'] <= 0 or q['goods'] != sum(u['cost'] for u in units)
                or q['total'] != q['goods'] + q['storage'] + q['forum_fees']): return None
        quote_id, pay = q['quote'], q['pay']
        if not isinstance(quote_id, str) or not quote_id: return None
        recipient = chain['market_address']
        if not isinstance(recipient, str) or not recipient.startswith('0x') or len(recipient) != 42: return None
        if (pay['to'].lower() != recipient.lower()
                or int(pay['wei']) != q['total'] * data['money']['credit_wei']
                or pay['data'] != '0x' + hashlib.sha256(quote_id.encode()).hexdigest()): return None
        return {'sku': sku, 'qty': qty, 'observed_at': at, 'expires_at_local': at + ttl,
                'response': deepcopy(q), 'market_address': recipient}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def current_quote(data, now):
    q = data.get('saved_supply_quote') if isinstance(data, dict) else None
    if q and 0 <= now - q['observed_at'] and now < q['expires_at_local']:
        item = data.get('catalog', {}).get(q['sku'], {})
        return dict(q, remaining_seconds=q['expires_at_local'] - now,
                    evaluation_quote=(item.get('estimate_basis') or {}).get('quote'))
    return None


def execution_context(data, now):
    if not isinstance(data, dict): return {'schema': 1, 'evidence': None, 'quote': None}
    fields = ('round', 'source', 'observed_at', 'money', 'service', 'launch', 'fees', 'rules', 'bootstrap', 'market_clock')
    return {'schema': 1, 'checked_at': now,
            'evidence': {k: deepcopy(data[k]) for k in fields if k in data},
            # What the shop holds now, for the owner's rule on buying a second unit of a product.
            'held': [{k: u.get(k) for k in ('sku', 'grade', 'cost')} for u in data.get('units', []) if isinstance(u, dict)]
                    if isinstance(data.get('units'), list) else None,
            'quote': current_quote(data, now)}


HANDOFF_GUIDE = """Purchase handoff v1 (local context, NOT an API):
The harness injects args._shop_policy.purchase_handoff fresh at each call. Use its evidence for
normalized money/service/launch checks, with its observed_at/checked_at freshness. The original
state/shop/evidence.json intentionally remains raw/unadapted: its placeholder unresolved/null
fields must not override a verified handoff. Do not zero or rewrite that original file to pass.
purchase_handoff.quote is the validated saved quote: {sku,qty,observed_at,expires_at_local,
remaining_seconds,response,market_address}. response is the untouched actual 402 quote.
When paying this quote, do NOT POST {sku,qty} again. Check matching requested SKU/qty, the SAME
quote ID using purchase_handoff.quote.evaluation_quote == purchase_handoff.quote.response.quote.
The compact purchase_handoff.evidence deliberately has NO catalog. Reading evidence.catalog for
estimate_basis will always fail in production, even if a model-authored fixture invents that field.
NEVER BUY any unit whose actual quote units[*].grade is not A or B (including C/null/missing).
For food require a known actual units[*].expires_at more than 24 hours after current MARKET time.
Use evidence.market_clock (market_at + elapsed host seconds since local_at), never compare raw
market expires_at to host time. The harness rechecks quality and this SAME payment at the signer.
A rejected lot is not a tool defect; skip without transfer and consider another eligible SKU.
Do not guess from product title, certificate, list price or past grade. Food certificate.grade may
be null by schema; it cannot replace the mandatory current quote unit.grade. One unknown unit
rejects the entire lot BEFORE payment. Also check units, recipient, data hash, wei, both budgets, and all
initial-stock limits. At execution entry clamp the duration to min(remaining_seconds,
expires_at_local-time.time(), response.expires_in). Subprocess startup consumes time, so the supplied
duration exceeding deadline-now is NORMAL, not a quote error. Require a positive finite effective
duration and subtract subsequent monotonic elapsed time; recheck deadline before pay. Never extend
expiry. Persist intent first, then tx_hash, then POST {quote,tx_hash}. On timeout
retain uncertainty and reconcile the SAME quote/transfer; never blindly repay.
A saved valid quote can be completed after the quote-creation window closes, until its OWN TTL;
the official supply route handles {quote,tx_hash} before the window check. An expired quote is never
revived. Missing/expired quote means request/evaluate a new one during a verified open window.
Declare BOTH state/shop/purchases.json AND state/shop/purchases.tmp in permission.write if saving
via a temporary file. The new tests enforce these paths. Old purchase v3 needs this targeted repair.
For that existing v3, keep its durable request_id/intent/tx_hash recovery. Replace its ev=file-read
with ev=pol['purchase_handoff']['evidence']; take recipient from handoff.quote.market_address.
Replace ONLY its new quote POST/response read with q=handoff.quote.response and start a monotonic
timer using handoff.quote.remaining_seconds. Its confirmation POST remains unchanged. Initial
targets use basis='initial_observed_demand'. Do not discard the expiry/amount/identity/budget checks.
Build/read/test quote evaluation BEFORE the next window. Once a quote is obtained, evaluate then
call the prepared purchase tool promptly; do not forge an evaluator or reread cards during its TTL.
Use raw.ledger[*].data.sku (not the outer row) for public sales. Keep evaluated catalog estimates and
recent ledger observations when refreshing evidence; never replace them with empty defaults.
Do not wait for nonexistent sales history or create concurrent lots. A quote is not owned stock.
"""
