"""Pilot budget, enforced independently of model proposals.

Legacy modes cap lifetime all-in spending. In held-skus mode the cap applies to the
purchase cost of stock CURRENTLY owned (reserved units included), so capital returns
to the budget only when a unit has actually left inventory through a verified sale.
"""
from strategy.economy import natural, timestamp


def exposure(data, limits):
    """(credits counted against the cap, cap, basis). Fails closed on bad data."""
    history = data['launch']
    spent = natural(history['spent_credits'])
    share = natural(history['capital_credits']) * limits['max_capital_percent'] // 100
    cap = limits.get('max_held_cost_credits')
    if data.get('validation_batch', {}).get('mode') == 'held-skus' and cap is not None:
        units = data['units']
        if not isinstance(units, list): raise ValueError('Verified inventory required')
        return sum(natural(u['cost'], 1) for u in units), min(natural(cap), share), 'held_cost'
    return spent, min(natural(limits['max_total_spend_credits']), share), 'lifetime_spend'


def phase(data, cfg, now):
    limits = cfg.get('sales_first', {})
    if not limits.get('enabled'): return None
    history = data['launch']
    acquired = natural(history['acquired_units'])
    used, budget, basis = exposure(data, limits)
    # A priced/paid order is NOT a settlement. Reader supplies reconciled receipts.
    settled = any(s.get('status') == 'settled' and isinstance(s.get('receipt_id'), str)
                  and s['receipt_id'] and 0 <= timestamp(s['at']) <= now
                  for s in data['sales'])
    needs_sale = limits.get('require_first_settlement', True)
    return {'name': 'pilot' if settled or not needs_sale else 'sell_first' if acquired else 'seed',
            'settlement_verified': settled, 'max_total_spend_credits': budget,
            'remaining_spend_credits': max(0, budget - used),
            **({'spend_basis': basis} if basis == 'held_cost' else {}),
            'max_distinct_skus': limits['max_distinct_skus'],
            'max_units_per_sku': data.get('validation_batch',{}).get('max_units_per_sku',1),
            'qualification': ('Purchase cost of currently owned stock; a verified sale frees its share.' if basis == 'held_cost'
                              else 'Cumulative all-in supply spending, including the first purchase; never reset on sale/restart.')}


def food_priority(product, cfg):
    """A preference only; a matching name never constitutes observed demand."""
    if product.get('kind') != 'food': return 0
    text = str(product.get('name', ''))
    terms = cfg.get('sales_first', {}).get('preferred_food_terms', [])
    return 2 if any(term in text for term in terms) else 1


GUIDE = """Demand-led small pilot (supersedes the previous wait-for-first-sale rule):
When validation_batch.mode is held-skus, CURRENT owned units are capped at validation_batch.max_held_skus
(reserved stock included). At the cap, wait for sales. Below it, buy one unit per transaction: a never-bought SKU
(one unit), or a SKU explicitly listed in validation_batch.profitable_rebuy_skus (latest verified sale positive
after fees, gas and billed storage), which may be rebought and owned up to max_units_per_sku at once.
The spending cap in this mode is sales_first.remaining_spend_credits with spend_basis held_cost: the purchase
cost of CURRENT owned stock (reserved included) may not exceed the cap; verified sales free capital, restarts do not.
Keep all economic guards; losses/unknown costs do not grant rebuys. Preserve
legacy duplicates for sale. This mode replaces the finite sixteen-unit target described below.
For legacy modes only (mode is not held-skus), when validation_batch.enabled is true its finite sales-flow trial overrides ALL replenishment
exceptions below: acquire only its remaining A/B units, up to its per-SKU lifetime limit, then stop buying
even after sales or a new analyst plan. Prioritize completing this bounded acquisition from
repeated direct demand now; do not wait for any first sale or public sales history. A current
evaluated profitable quote and normal payment checks are still mandatory. Each transaction remains ONE unit;
a second unit of a previously bought SKU requires another fresh quote and evaluation. On batch completion,
serve customers and market the stock while waiting for the owner's sales-flow review.
When execution_pricing.profile is turnover-v1, use its verified gas forecast (not the full cash
reserve as an expense), execution_pricing.holding_seconds storage, observed fees, 5% positive expected profit and zero
additional risk haircut. Holding is normally 86400 seconds. Use the 21600-second forecast to fill verified free slots.
Each purchase is one unit of an eligible SKU. Reservations count toward the slots. This is a cost
forecast, not a promise to sell within six hours. Food must have strictly more than 172800 seconds
remaining on the market clock. The harness independently enforces 5%. This profile supersedes the 5% profit/risk rule below.
Do not alter the wallet gas reserve, analyst revenue estimate, grade floor or spending cap.
Repeated direct inquiries now take precedence over fixed food preferences. The demand role provides
reactive signals only after two distinct inquiry threads in six hours. Such an unseen SKU may fill
one of EIGHT currently held SKU slots even when eight SKUs were tried historically; this exception
does NOT reset lifetime spending, authorize another unit of unsold stock or permit unprofitable rebuys.
Unknown acquisition history still blocks purchases. Marketing announces only confirmed receipts
matched to current available inventory. No forum hype or quote response counts as owned stock.
Do NOT wait for the sweet-potato snack or any first sale before trying another demanded SKU.
Continue selling current verified inventory. Refresh the public description/card to match actual
stock, reply promptly with a valid quote, and promote only truthful stock/terms without forum spam.
Ordinary non-reactive pilots remain limited to EIGHT distinct SKUs lifetime, INCLUDING existing stock.
One held unit per pilot SKU; reactive demand can replace a freed SKU slot under the same cumulative budget.
Within the eight-SKU cap: prioritize demanded rice and eggs, not
three versions of the same product when both categories have supported, affordable candidates.
These are ceilings, not compulsory purchases. Prefer fresh direct customer requests, then actual
recent public settlements. A popular name, category list or another shop's rank is not demand proof.
Do not wait for the operations model's 20-task threshold. Cumulative all-in supply spending is
capped at 150,000 credits (and 10%
of actual starting capital if smaller), INCLUDING the original purchase. This ceiling is deliberately
conservative; sales/restarts do not replenish it. Only replenish a SKU with recent verified positive
net profit after cost, gas, fees, storage and refunds. No sale or negative profit means no repeat buy.
Refresh confirmed lifetime purchased_skus and acquired_units/spent_credits from deduplicated receipts.
Do not guess empty history. Slow stock gets truthful promotion/negotiation within calculated floors,
not additional units. Lack of payment or settlement proof is not sales success.
Use the verified complete ledger observation from the background reader; avoid a redundant
recent-ledger pass when the full ledger timestamp is fresh. Evaluate the actual quote using plausible recent same-SKU
sale prices, grade/expiry, fees, actual/estimated purchase gas, holding cost and risk. Catalog list
price is a ceiling/reference, not a guaranteed sale price. If same-grade public sales are absent,
a validated Opus price estimate backed by two distinct recent direct inquiry conversations can
authorize a one-unit pilot only; preserve grade constraints and at least 5% expected net profit. If the old evaluator hardcodes list_price
as expected revenue or omits gas, inspect and re-forge it with offline fixtures before relying on it.
Keep enough shelf life under current initial_stock rules; do not force-buy eggs near expiry.
Before checkout use calculated_terms: the harness blocks below-floor prices and unsupported grade/
warranty claims. Obtain fresh inventory/cost data if terms are unavailable.
The purchased-only accounting adapter verifies chain receipts, contiguous nonces, exact balance,
owned units and signer history. It resolves only the old placeholder id=reconciliation before any
checkout. After a checkout exists, re-forge the reader's hardcoded sales=[] / complete=False /
pending_outgoing=None stub into general order reconciliation: inspect reservations and checkout events,
query the exact buyer payment/clearing receipts, match order and unit IDs, and update paid/settled/refund
states and net profit. Never mark a signed checkout as settled or clear uncertain obligations.
Pilot targets have basis=pilot_observed_demand, distinct from legacy initial_observed_demand:
the harness validates observed demand, lifetime distinct SKUs, one-unit depth and cumulative
budget. Do not apply the old TWO lifetime seed-unit rule to this explicitly authorized later phase.
Use current inventory_analysis caps for both phases and validate every actual saved quote.
"""
