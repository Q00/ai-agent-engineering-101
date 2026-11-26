"""Small, cumulative pilot budget, enforced independently of model proposals."""
from strategy.economy import natural, timestamp


def phase(data, cfg, now):
    limits = cfg.get('sales_first', {})
    if not limits.get('enabled'): return None
    history = data['launch']
    acquired = natural(history['acquired_units'])
    spent = natural(history['spent_credits'])
    # A priced/paid order is NOT a settlement. Reader supplies reconciled receipts.
    settled = any(s.get('status') == 'settled' and isinstance(s.get('receipt_id'), str)
                  and s['receipt_id'] and 0 <= timestamp(s['at']) <= now
                  for s in data['sales'])
    budget = min(natural(limits['max_total_spend_credits']),
                 natural(history['capital_credits']) * limits['max_capital_percent'] // 100)
    return {'name': 'pilot' if settled else 'sell_first' if acquired else 'seed',
            'settlement_verified': settled, 'max_total_spend_credits': budget,
            'remaining_spend_credits': max(0, budget - spent),
            'max_distinct_skus': limits['max_distinct_skus'],
            'max_units_per_sku': 1,
            'qualification': 'Cumulative all-in supply spending, including the first purchase; never reset on sale/restart.'}


GUIDE = """Sales-first operating policy:
Sell current verified inventory before expanding. Refresh the public description/card to match actual
stock, reply promptly with a valid quote, and promote only truthful stock/terms without forum spam.
Until the first verified settlement, no additional purchase after the seed unit. Do NOT wait for the
operations model's 20-task threshold to sell. After settlement, pilot up to FIVE distinct SKUs, one
held unit each. This is a ceiling, not a requirement to buy five. Prioritize fresh direct customer
requests over public sales. Cumulative all-in supply spending is capped at 50,000 credits (and 10%
of actual starting capital if smaller), INCLUDING the original purchase. This ceiling is deliberately
conservative; sales/restarts do not replenish it. Only replenish a SKU with recent verified positive
net profit after cost, gas, fees, storage and refunds. No sale or negative profit means no repeat buy.
Refresh confirmed lifetime purchased_skus and acquired_units/spent_credits from deduplicated receipts.
Do not guess empty history. Slow stock gets truthful promotion/negotiation within calculated floors,
not additional units. Lack of payment or settlement proof is not sales success.
Before checkout use calculated_terms: the harness blocks below-floor prices and unsupported grade/
warranty claims. Obtain fresh inventory/cost data if terms are unavailable.
The purchased-only accounting adapter verifies chain receipts, contiguous nonces, exact balance,
owned units and signer history. It resolves only the old placeholder id=reconciliation before any
checkout. After a checkout exists, re-forge the reader's hardcoded sales=[] / complete=False /
pending_outgoing=None stub into general order reconciliation: inspect reservations and checkout events,
query the exact buyer payment/clearing receipts, match order and unit IDs, and update paid/settled/refund
states and net profit. Never mark a signed checkout as settled or clear uncertain obligations.
Pilot targets have basis=pilot_observed_demand, distinct from legacy initial_observed_demand:
the harness validates the first settlement, lifetime distinct SKUs, one-unit depth and cumulative
budget. Do not apply the old TWO lifetime seed-unit rule to this explicitly authorized later phase.
Use current inventory_analysis caps for both phases and validate every actual saved quote.
"""
