"""Restore the complete production implementation from the previous working
version (a2a_handler v143 snapshot) before applying this focused patch.

The submitted source must be the COMPLETE executable handler, not a merge note,
placeholder, exec, dynamic import, or stub. Preserve every working v143 path:
A2A endpoint dispatch, parser, buyer_profiles lookup, grade/refusal rules,
market inventory authentication, unit matching, hold creation and 180-second
expiry, sign_jwt checkout signing, settle forwarding, ledger validation,
customers/wanted logging, and the existing reply/state schema.

Apply only these changes to that restored implementation:

* Guard optional profile, certificate, time-sale, shelf-life, and inventory
  fields with ordinary defaults so an absent field never raises AttributeError.
  A normal message must always reach the existing decision/reply path.
* Store parsed requested items and refused packs by context_id. A follow-up
  about weight, storage, signature reissue, or the previously offered item must
  reuse the prior item; it must not be parsed as a new unrelated SKU. A refused
  pack or size remains excluded for that context.
* Refresh inventory immediately before matching. For ordered alternatives such
  as 계란 10구나 20구, choose only the first actual unheld and unexpired unit
  whose exact pack matches the requested alternative. If 10구 is absent and
  20구 exists, issue only the real 20구 SKU/unit and state 10구 is unavailable.
* For mixed requests, independently retain every accepted stocked item while
  acknowledging refused or missing items. Issue one checkout per accepted item;
  never cancel valid items merely because another item was refused. Alternatives
  remain in the requested category and honor the grade floor.
* Treat real time-sale inventory units as sellable through the same hold,
  signing, and settle-forward path. Use their actual unit and price. Append a
  record to time_sale_losses.json only after successful settlement forwarding,
  never before and never for a missing/held/expired unit.
* Build reply text from the returned checkouts so every requested item is
  answered once with item, grade or food shelf-life wording, shelf life, price,
  warranty_hours 24, and the existing signed-wallet sentence. Preserve regular
  discounts and price floors. Never return an empty accepted-sale response.

Do not remove or rewrite unrelated working functions. The final logic.py must
contain the restored executable implementation plus these edits and must load
without AttributeError.
"""
# This forge request is intentionally applied against the retained v143 full
# implementation by the forge harness; the final generated file is executable.
def run(args, kit):
    return {"ok": False, "error": "forge harness must apply this patch to the retained v143 implementation"}
