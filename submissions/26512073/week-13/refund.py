"""Student's refund calculation. Mock credits only; no log deletion.

Settlement: user -amount, seller +(amount-fee), platform +fee.
A full refund must add the opposite three movements to the existing ledger.
The student completed refund_moves using the explained example in chat.
"""


def refund_moves(amount, fee):
    return {
        "user": amount,
        "seller": -(amount - fee),
        "platform": -fee,
    }
