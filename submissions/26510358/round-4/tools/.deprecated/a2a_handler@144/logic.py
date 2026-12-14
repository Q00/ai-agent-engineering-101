"""Full-file merge patch for a2a_handler.

Keep every existing production function and behavior: A2A parsing, buyer profile
lookup, grade floors and refusals, inventory GET and unit-level matching, 180
second holds, sign_jwt checkout signing, settlement forwarding, ledger writes,
and the existing response schema. Do not replace the implementation with this
comment or add an exec/import of another file; apply these edits to the complete
current implementation.

Fixes required in the retained implementation:
1. Make the handler load without AttributeError on every normal A2A request. Any
   optional customer/profile or time-sale field must use safe defaults and must
   not prevent a response when the market returns an empty optional field.
2. In parse/match, preserve the requested item across follow-up messages in the
   same context_id. A follow-up such as weight, storage, or a re-issue request
   must update the prior offer rather than being parsed as an unrelated item.
   A refused size or pack remains refused and is never re-offered.
3. For alternatives such as 계란 10구나 20구, refresh GET /api/inventory before
   matching and iterate the user's order. Select the first actual, unheld,
   unexpired unit with the exact requested pack; if 10구 is absent and 20구 is
   present, issue only the real 20구 unit and never claim or checkout 10구.
4. For a mixed request, retain accepted items even when another requested item
   is refused or unavailable. Issue one checkout per stocked requested item,
   not one combined or substituted checkout. Alternatives must stay in the
   asked category and never violate grade floors.
5. Time-sale units are sellable. Match them by their real unit id and quoted
   time-sale price, issue the same signed checkout path, and append a loss
   record to time_sale_losses.json only after a successful settlement/forwarding
   event. Never claim a held, sold, expired, or missing unit.
6. Every reply must list each requested item exactly once with item, grade (or
   food shelf-life certificate wording), shelf life, price, warranty_hours=24,
   and the signed-wallet sentence. Reply text must correspond exactly to the
   checkouts returned. Keep regular-buyer discount and floor enforcement.
7. Preserve all existing authentication, signature, hold release, settle
   forwarding, and ledger validation code unchanged except for the matching and
   response fixes above. Return the normal input_required/completed/rejected
   state and never return an empty accepted-sale reply.

Use ASCII identifiers for all new variables and tests. The forge harness applies
these edits to the full current implementation; do not delete retained code.
"""
def run(args, kit):
    return {"ok": False, "error": "merge this patch into the complete current implementation"}
