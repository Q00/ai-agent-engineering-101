"""Checkout argument and pre-dispatch error contract; no signer or market I/O."""
import re

POLICY_PREFIX = 'Checkout blocked by local policy: '
# Exact harness errors only. Never classify arbitrary tool failures/timeouts by
# prefix: a failed tool may already have signed or sent a payment.
POLICY_REASONS = frozenset({
    'Refresh verified inventory, costs and fees',
    'No fresh available unit with verified costs',
    'SKU differs from owned unit',
    'Price is below the verified fee-adjusted floor',
    'Claim exceeds observed grade',
    'Warranty exceeds current policy',
    'Expected a verified nonnegative integer',
})


def customer_checkout_args(args, terms, stock):
    """Bind the model's selected unit to its observed SKU/grade, never prose.

    The model selects the product and price. Grade is an observation, not a
    model-authored promise. Execution revalidates freshness, floor and locks.
    """
    term = next((t for t in terms or [] if t.get('unit_id') == args.get('unit_id')), None)
    unit = next((u for u in stock if u.get('id') == args.get('unit_id')), None)
    if not term or not unit or unit.get('available') is not True:
        raise ValueError('No verified customer checkout unit')
    grade = term.get('observed_grade')
    if grade not in ('A', 'B', 'C') or unit.get('grade') != grade:
        raise ValueError('No consistent observed grade')
    if args.get('sku') not in (None, '', term.get('sku')) or unit.get('sku') != term.get('sku'):
        raise ValueError('Checkout SKU does not match selected stock')
    # An explicit conflicting grade is a different offer; do not silently
    # change it. Free-form descriptions are not quality claims in this API.
    claim = args.get('claim')
    if claim is not None:
        if not isinstance(claim,str) or set(re.findall(r'(?<![A-Za-z])[ABC](?![A-Za-z])',claim)) != {grade}:
            raise ValueError('Model grade differs from observed stock')
    return dict(args, sku=term['sku'], claim=grade)
