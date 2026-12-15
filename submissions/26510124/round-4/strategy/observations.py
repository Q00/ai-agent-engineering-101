"""Pure schema adapter for saved observations; no market I/O or trade actions.

Mapping checked against market/server.py inventory/storage_due and the clearing
entity card on 2026-11-25. Local obligations are deliberately NOT invented here.
"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
from strategy.bootstrap import first_trade
from strategy.purchased import purchased_only
from strategy.handoff import saved_quote, current_quote
from strategy.reservations import overlay as reservation_overlay, RESERVATION_ERROR


def scaled(value, factor, minimum=0):
    if type(value) not in (int, float):
        raise ValueError('numeric observation required')
    result = Decimal(str(value)) * factor
    if not result.is_finite() or result < minimum or result != result.to_integral_value():
        raise ValueError('exact nonnegative integer conversion required')
    return int(result)


def project(raw):
    """Only exact public fields. Never recursively search unrelated objects."""
    inv, chain = raw.get('inventory', {}), raw.get('chain', {})
    if not isinstance(inv, dict) or inv.get('round') != 4 or not isinstance(chain, dict):
        return {}
    result = {}
    for target, value, factor, minimum in (
        ('money.credit_wei', chain.get('credit_wei'), 1, 1),
        ('fees.seller_bps', chain.get('market_fee_bps'), 1, 0),
        # Round 4 clearing subtracts n = half the advertised network fee from
        # the seller's receipt. Buyer actual gas is a different calculation.
        ('fees.seller_fixed', chain.get('network_fee_credits'), Decimal('0.5'), 0),
        ('launch.capital_credits', inv.get('start'), 1, 0),
        ('storage_due_credits', inv.get('storage_due_with_next_lot'), 1, 0),
        ('rules.storage_per_day_bps', inv.get('storage_per_day'), 10000, 0),
        ('rules.goods_hold_seconds', inv.get('goods_lose_a_grade_every_hours'), 3600, 1),
    ):
        try:
            result[target] = scaled(value, factor, minimum)
        except (ValueError, InvalidOperation):
            pass
    # Inventory credits are truncated by the server. Never overwrite exact RPC
    # balance_wei with balance * credit_wei, which would discard fractional credits.
    return result


RAW_LIMIT = 128_000_000


def saved_raw(root):
    path = Path(root) / 'state/shop/evidence_raw.json'
    # Complete paginated ledgers exceed the compact normalized snapshot budget.
    # Still bound memory; the generated reader should archive/filter older rows.
    # 2026-12-01: the complete ledger alone reached 28 MB (51,226 rows, about 5.5 MB more a day) and the
    # 32 MB bound stopped every reconciliation. The bound is a memory guard, not a correctness rule.
    if path.stat().st_size > RAW_LIMIT:
        raise ValueError('raw observations too large')
    saved = json.loads(path.read_text())
    if not isinstance(saved.get('raw'), dict):
        raise ValueError('raw observations must be an object')
    # The file holds only a recent window once old rows are archived; accounting gets the whole ledger.
    if isinstance(saved['raw'].get('ledger'), list):
        from ledger_archive import full
        saved['raw']['ledger'] = full(root, saved['raw']['ledger'])
    return saved


def clock_window(window, observed_at, received_at=None):
    """Map a market schedule onto the host clock, without changing either clock.

    Prefer the reader's per-response receipt timestamp. Older readers only supply
    the snapshot timestamp; that is an estimate, and the live quote remains final.
    """
    values = [window.get(k) for k in ('now', 'opens_at', 'closes_at')]
    anchor = observed_at if received_at is None else received_at
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
           for v in [*values, observed_at, anchor]):
        raise ValueError('invalid market clock sample')
    market_now, opens, closes = values
    if (window.get('round') != 4 or type(window.get('open')) is not bool
            or closes <= opens or window['open'] != (opens <= market_now < closes)
            or not observed_at <= anchor <= observed_at + 300):
        raise ValueError('inconsistent market clock sample')
    offset = anchor - market_now
    clock = {'market_at': market_now, 'local_at': anchor,
             'local_minus_market_seconds': offset,
             'anchor': 'response_received_at' if received_at is not None else 'snapshot_estimate'}
    return clock, {'opens_at': opens + offset, 'closes_at': closes + offset}


def supply_timing(data, now):
    if not isinstance(data, dict) or not isinstance(data.get('market_clock'), dict):
        return {'status': 'unknown', 'open': False}
    clock, window = data['market_clock'], data['supply_window']
    age = now - clock['local_at']
    opens, closes = window['opens_at'], window['closes_at']
    if not 0 <= age <= 900 or now >= closes:
        return {'status': 'refresh_required', 'open': False}
    return {'status': 'estimated', 'open': opens <= now < closes,
            'market_now': clock['market_at'] + age,
            'local_minus_market_seconds': clock['local_minus_market_seconds'],
            'anchor': clock['anchor'], 'opens_at_local': opens, 'closes_at_local': closes,
            'seconds_until_open': max(0, opens - now), 'seconds_until_close': closes - now,
            'quote_required': True}


def adapt_saved(root, data):
    result = _adapt_saved(root, data)
    states = (result.get('purchase_reconciliation') or {}).get('reservation_states', {})
    return reservation_overlay(root, result, states)


def _adapt_saved(root, data):
    """Overlay exact conversions only for the SAME reader observation timestamp.

    Preserve original files, service incidents, missing fields and uncertainty.
    A later raw snapshot may not make older reconciliation appear fresh.
    """
    data = deepcopy(data)
    data.pop('bootstrap', None)  # Only the harness validator may supply this flag.
    data.pop('market_clock', None)
    data.pop('saved_supply_quote', None)
    data.pop('purchase_reconciliation', None)
    data.pop('inventory_observed_at', None)
    try:
        saved = saved_raw(root)
        if saved.get('observed_at') != data.get('observed_at') or data.get('round') != 4:
            return data
        result = deepcopy(data)
        for target, value in project(saved['raw']).items():
            section, dot, field = target.partition('.')
            if dot:
                if not isinstance(result.get(section), dict): result[section] = {}
                result[section][field] = value
            else:
                result[section] = value
        proof = first_trade(root, saved, result)
        if proof:
            result['bootstrap'] = proof
            result['money']['pending_outgoing_wei'] = 0
            result['launch'].update(acquired_units=0, spent_credits=0, purchased_skus=[])
            result['service'] = {'checked_at': proof['checked_at'], 'unresolved': []}
        bought = purchased_only(root, saved, result)
        if bought:
            result['purchase_reconciliation'] = {k: v for k, v in bought.items() if k not in ('units','verified_sales')}
            result['money']['pending_outgoing_wei'] = 0
            result['launch'].update({k: bought[k] for k in ('acquired_units', 'spent_credits', 'purchased_skus')})
            result['service'] = {'checked_at': bought['checked_at'], 'unresolved': []}
            result['errors'] = [e for e in result.get('errors',[]) if e != RESERVATION_ERROR]
        # An empty shop has no per-unit grade timestamps. Preserve the real
        # final inventory GET time, only after independent accounting succeeds.
        inventory_at=saved.get('inventory_observed_at')
        if ((bought or proof) and result.get('units')==[]
                and saved['raw'].get('inventory',{}).get('units')==[]
                and type(inventory_at) in (int,float) and math.isfinite(inventory_at)
                and saved['observed_at']<=inventory_at<=saved['observed_at']+300):
            result['inventory_observed_at']=inventory_at
        # A stock-empty shop still needs the market catalog to evaluate requests.
        catalog = saved['raw'].get('catalog')
        if isinstance(catalog, list):
            existing = result.get('catalog') if isinstance(result.get('catalog'), dict) else {}
            result['catalog'] = {row['sku']: dict(existing.get(row['sku'], {}), **{
                k: row[k] for k in ('kind', 'name', 'list_price', 'shelf_hours') if k in row})
                for row in catalog if isinstance(row, dict) and isinstance(row.get('sku'), str)}
        window = saved['raw'].get('restock')
        if isinstance(window, dict) and window.get('round') == 4:
            if 'now' in window:
                try:
                    clock, mapped = clock_window(window, saved['observed_at'], saved.get('restock_received_at'))
                    result['market_clock'] = clock
                    result['supply_window'] = mapped
                    result['next_supply_at'] = mapped['opens_at']
                    # This exact legacy error was a cross-clock comparison. Keep
                    # all HTTP/parse/financial errors and the original files.
                    if isinstance(result.get('errors'), list):
                        result['errors'] = [e for e in result['errors'] if e != 'restock:invalid_or_stale_window']
                except ValueError:
                    result.pop('supply_window', None)
                    result['next_supply_at'] = None
            else:
                opens = scaled(window.get('opens_at'), 1)
                closes = scaled(window.get('closes_at'), 1, 1)
                if closes > opens:
                    result['supply_window'] = {'opens_at': opens, 'closes_at': closes}
                    result['next_supply_at'] = opens
        if bought and result.get('market_clock'):
            offset = result['market_clock']['local_minus_market_seconds']
            if bought['verified_sales']:
                from strategy.economy import storage_forecast
                result['sales'] = []
                for sale in bought['verified_sales']:
                    verified = bought['units'][sale['unit_id']]; unit = verified['raw']
                    storage = storage_forecast([unit], result['rules'], max(0,sale['at']-unit['supplied_at']))
                    overhead=verified['acquisition_overhead_credits']
                    before_storage=sale['net_received']-unit['cost']-overhead
                    result['sales'].append(dict(sale, at=sale['at']+offset,
                        name=unit.get('name',sale['sku']), purchase_cost=unit['cost'],
                        seller_fee=sale['price']-sale['net_received'], acquisition_overhead_credits=overhead,
                        profit_before_storage_estimate=before_storage, estimated_storage_cost=storage,
                        # The market bills storage with the next lot; that charge is already in
                        # acquisition overhead. Ledger evidence (2026-11-30): billed storage was
                        # ~7% of the 12%/day accrual, so the forecast stays informational only.
                        profit_basis='charged_storage', net_profit=before_storage))
            for unit in result['units']:
                verified = bought['units'].get(unit['id'])
                if not verified: continue
                raw_unit = verified['raw']
                if any(unit[k] != raw_unit[k] for k in ('sku', 'kind', 'cost')): continue
                unit['acquisition_overhead_credits'] = verified['acquisition_overhead_credits']
                # Lifetime storage is a conservative price reserve, not a claim
                # that this amount is currently payable. Never add it to debt.
                unit['storage_cost_basis'] = 'lifetime_upper_bound'
                unit['storage_cost'] = 0
                unit['supplied_at'] = raw_unit['supplied_at'] + offset
                if unit['kind'] == 'food': unit['expires_at'] = raw_unit['expires_at'] + offset
        from strategy.demand import observed_demand
        result['demand_signals'] = observed_demand(root, saved, result)
        quote = saved_quote(root, result, saved['raw'].get('chain', {}))
        if quote: result['saved_supply_quote'] = quote
        return result
    except (OSError, ValueError, TypeError, AttributeError, InvalidOperation):
        return data


def supply_horizon(data, now):
    """An opening in the past is valid while its verified window is still open."""
    if current_quote(data, now):
        return now  # Existing quote has its own TTL; no new quote is requested.
    window = data.get('supply_window', {})
    if isinstance(window, dict):
        opens, closes = window.get('opens_at'), window.get('closes_at')
        if type(opens) in (int, float) and type(closes) in (int, float) and 0 <= opens <= now < closes:
            return now
    return data.get('next_supply_at')


NORMALIZATION_GUIDE = """Concrete normalization repair (do NOT search deep for internal aliases):
inventory.start is a scalar initial grant -> launch.capital_credits.
inventory.storage_due_with_next_lot -> storage_due_credits.
inventory.storage_per_day * 10000 -> rules.storage_per_day_bps (0.12 -> 1200).
inventory.goods_lose_a_grade_every_hours * 3600 -> rules.goods_hold_seconds (48 -> 172800).
Restock timestamps use the MARKET clock, not this host's clock. Keep untouched
raw.restock={round,now,open,opens_at,closes_at}; record top-level restock_received_at=time.time()
immediately after the successful HTTP response, and observed_at at snapshot start.
Use an uncached live response; record failures explicitly. Do NOT reject a window merely because
host time differs from restock.now. The harness maps market times to local times using
offset=restock_received_at-restock.now (older readers use observed_at as an estimate).
Its supply_timing gives open, seconds_until_open/close and the current offset. Refresh a closed or
expired sample; never extrapolate the next window or reuse a fixed 742-second adjustment.
Readiness and money are separate gates: an open window alone does not authorize purchasing.
For quote expiry, read the actual card/quote contract: current supply quotes carry expires_in seconds.
Measure remaining TTL with monotonic elapsed time since receipt; do NOT invent expires_at or compare
market absolute timestamps directly with host time. Revalidate the actual quote before paying.
The local adapter applies those exact conversions from evidence_raw.json ONLY when observed_at
matches evidence.json. It never supplies missing local reconciliation or authorizes spending.
For the current clearing contract m=floor(price*market_fee_bps/10000), n=network_fee_credits/2:
seller receives price-m-n. seller_bps=market_fee_bps; seller_fixed=n (currently 210, NOT 420).
Read and verify clearing's current description before applying this. Buyer fees do not block a
shop-only reader; if implementing a buyer, include its actual total transfers AND estimated gas.
Gas reserve is our local budget: query eth_gasPrice and estimate/bound proposed transaction gas,
reserve gas_limit*gas_price in wei (with a conservative margin); persist the calculation inputs.
pending_outgoing_wei, launch.acquired_units/spent_credits and forum_due_credits are LOCAL reconciled
totals, not fields in /api/chain, scalar inventory.balance/start, or forum post arrays. Read saved
purchase intents, refunds, actual payment/chain receipts and complete shop supply/settlement history.
For a never-used wallet, follow First-trade repair below; that bounded proof avoids requiring
nonexistent purchase files. Unknown forum fees stay unknown until the all-in supply quote.
Reconcile confirmed supply totals including storage and fees; deduplicate quote/tx IDs. An empty
current inventory is NOT proof of zero historical purchases. If a complete check proves no prior
operations/obligations, record zero with that evidence; otherwise keep an explicit incident.
next_dislike_fee is the cost of a FUTURE dislike, NOT an outstanding debt. Reconcile prior vote
responses' fee_added_to_next_lot and paid supply fees. Never infer debt from public forum posts.
/api/demand is category metadata, NOT customer_request/public_sale events. Keep it in raw data;
demand_signals is [] until a real request/ledger event with ID, SKU, timestamp and source is observed.
Catalog list_price is a reference price, NOT a wholesale unit cost or net-profit estimate. Preserve
it in raw/catalog context and derive conservative launch estimates from verified supply information.
service.unresolved must contain {id,kind} objects, not error strings. Missing observations belong
in an errors list; unresolved financial incidents must remain until reconciled. Tests must assert
actual normalized values, not merely isinstance(value,dict). Read state/shop/evidence_raw.json
through your reader; repair one specific issue, call it once, then inspect the new diagnostics.
Synthetic refund record with all-zero tx_hash is NOT a confirmed chain payment. Preserve it as
test contamination, verify against the original order/chain and keep it out of completed totals.
"""
