"""Pure schema adapter for saved observations; no market I/O or trade actions.

Mapping checked against market/server.py inventory/storage_due and the clearing
entity card on 2026-11-25. Local obligations are deliberately NOT invented here.
"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from strategy.bootstrap import first_trade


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


def saved_raw(root):
    path = Path(root) / 'state/shop/evidence_raw.json'
    if path.stat().st_size > 2_000_000:
        raise ValueError('raw observations too large')
    saved = json.loads(path.read_text())
    if not isinstance(saved.get('raw'), dict):
        raise ValueError('raw observations must be an object')
    return saved


def adapt_saved(root, data):
    """Overlay exact conversions only for the SAME reader observation timestamp.

    Preserve original files, service incidents, missing fields and uncertainty.
    A later raw snapshot may not make older reconciliation appear fresh.
    """
    data = deepcopy(data)
    data.pop('bootstrap', None)  # Only the harness validator may supply this flag.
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
            result['launch'].update(acquired_units=0, spent_credits=0)
            result['service'] = {'checked_at': proof['checked_at'], 'unresolved': []}
        # A stock-empty shop still needs the market catalog to evaluate requests.
        catalog = saved['raw'].get('catalog')
        if isinstance(catalog, list):
            existing = result.get('catalog') if isinstance(result.get('catalog'), dict) else {}
            result['catalog'] = {row['sku']: dict(existing.get(row['sku'], {}), **{
                k: row[k] for k in ('kind', 'name', 'list_price', 'shelf_hours') if k in row})
                for row in catalog if isinstance(row, dict) and isinstance(row.get('sku'), str)}
        from strategy.demand import observed_demand
        result['demand_signals'] = observed_demand(root, saved, result)
        window = saved['raw'].get('restock')
        if isinstance(window, dict) and window.get('round') == 4:
            opens = scaled(window.get('opens_at'), 1)
            closes = scaled(window.get('closes_at'), 1, 1)
            if closes > opens:
                result['supply_window'] = {'opens_at': opens, 'closes_at': closes}
                result['next_supply_at'] = opens
        return result
    except (OSError, ValueError, TypeError, AttributeError, InvalidOperation):
        return data


def supply_horizon(data, now):
    """An opening in the past is valid while its verified window is still open."""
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
restock.{opens_at,closes_at} -> supply_window. An open window is usable until closes_at;
do not replace opens_at with null merely because the opening has already happened.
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
