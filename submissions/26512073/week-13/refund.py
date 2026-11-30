"""Student's refund calculation. Mock credits only; no log deletion.

Settlement: user -amount, seller +(amount-fee), platform +fee.
A full refund must add the opposite three movements to the existing ledger.
Complete refund_moves using the explained example in chat before connecting it.
"""


def refund_moves(amount, fee):
    raise NotImplementedError('Add the three opposite movements here')
