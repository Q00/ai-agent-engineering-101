"""Edit specification applied by the forge harness to the supplied full current files.
Keep the complete current implementation; do not replace it with this stub.
Required patch: preserve all alternative pack constraints; after inventory refresh,
try alternatives in user order and select the first pack having an actual available
unit. For ‘계란 10개나 20개짜리’, if only 계란 20구 exists, issue exactly that
20구 unit with its real grade, shelf life and price. Never issue absent 10구.
Preserve C-12 mixed refusal, holds, signing, settle forwarding and all prior tests.
Add an ASCII-named regression test for this case.
"""

def run(args, kit):
    # The forge harness replaces this edit specification into the supplied full
    # implementation and retains the existing production run function.
    return {"ok": False, "error": "full-file edit must be applied by forge harness"}
