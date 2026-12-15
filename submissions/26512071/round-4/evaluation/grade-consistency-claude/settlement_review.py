"""SOURCE-READY, not wired: post-settlement grade review for one sealed sale.

The Round 4 market does not enforce our checkout terms at settlement: the buyer may POST /api/settle
itself, a checkout JWT carries no expiry the market checks, and settlements carry no claim_honest.
So the desk's pre-delivery guard cannot stop a late settlement of a JWT it already delivered. This
function only classifies what the shop can read afterwards (its own journaled payload and its own
read of GET /api/ledger/sealed); it never refunds, re-signs, votes or edits any record.
"""
import math

FIELDS = ('item', 'price', 'claim')


def review(issued, settled, grade_at_settlement=None):
    """issued: the journaled checkout payload. settled: the decrypted sealed ledger data.
    grade_at_settlement: the unit's inventory grade the shop itself observed nearest the settlement
    time, or None when it has no such observation. Returns {'status', 'reasons', 'notes'}."""
    if not isinstance(issued, dict) or not isinstance(settled, dict):
        return {'status': 'review', 'reasons': ['unreadable'], 'notes': []}
    reasons, notes = [], []
    for k in FIELDS:
        if settled.get(k) != issued.get(k):
            reasons.append(k + '_differs_from_issued')
    if grade_at_settlement is None:
        reasons.append('current_grade_at_settlement_unobserved')
    elif grade_at_settlement != issued.get('claim'):
        reasons.append('grade_changed_before_settlement')
    hist = settled.get('grade')     # the certificate's supply-time grade, kept next to the claim
    if hist is not None and hist != issued.get('claim'):
        notes.append('historic_certificate_grade_differs (supply evidence, not the current condition)')
    hours = settled.get('hours_after_sale')
    if hours is not None and (isinstance(hours, bool) or not isinstance(hours, (int, float)) or not math.isfinite(hours)):
        reasons.append('malformed_hours_after_sale')
    return {'status': 'review' if reasons else 'consistent', 'reasons': reasons, 'notes': notes}
