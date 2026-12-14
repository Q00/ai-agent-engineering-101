"""Preserve the complete current a2a_handler implementation and apply only the A-33 patch.

The forge harness merges this edit into the supplied full implementation.  The
existing parser, customer memory, grade/refusal handling, inventory refresh,
180-second holds, sign_jwt checkout creation, ledger logging and settle forwarding
must remain unchanged.  In the alternative-pack branch, refresh inventory before
matching and iterate requested alternatives in their original order.  A candidate
is selectable only when an actual unheld, unexpired unit matching that exact pack
exists.  For the utterance ‘계란 10개나 20개짜리’, if 10구 is absent and 20구 is
available, issue exactly one real 20구 unit and quote its actual SKU, grade, shelf
life and price.  Never create a checkout for the absent 10구 pack, and never claim
that an absent pack is stocked.  Preserve C-12 mixed refusal behavior: accepted
items still receive checkouts while refused/unavailable items are acknowledged.
Use ASCII-only names in the added regression code.
"""

def run(args, kit):
    # This source is an edit specification consumed by the forge harness, which
    # applies it to the complete current production file rather than replacing it.
    return {"ok": False, "error": "full-file edit must be applied by forge harness"}
