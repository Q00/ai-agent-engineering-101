# Confirmed checkout turn — isolated integration check, no deployment

On resuming the incident, the active sales logic was already `5a5664c9…`
(bundle `7f437cd054100cfc846fa64d3d863c89bba7bebeae4db6053765dc7a18565eae`).
It can recognize the dispatcher-supplied waiting text and buyer. This is
not the `896e1dba…` implementation observed in the original failed turn.
The sales tool, prices, inventory and signing permissions were not edited.

Candidate pair: `kit/agent_kit.py` and `kit/forge_runner.py`. The parent
rechecks the pending event and creates a separate runner context; the child
only sets `Kit.waiting_manager` for a verified sales call with the matching
task and buyer. Normal A2A entry still defers. The model receives a failure,
not a promise of later issuance, for a deferred attempted manager checkout.
Treat the two kit files as one release unit; do not update just one of them.

Aquarium scratch integration: real dispatcher, real child runner, pinned sales
bundle and permission manifest, fake local inventory and signer, no network,
no customer channel. Results:

| Check | Observed |
| --- | --- |
| Ordinary stock inquiry on A2A entry | deferred, 0 signatures |
| Pending tea purchase, B grade, one item | 1 mock signature |
| Repeat of that task during the live reservation | 0 additional signatures |
| Attach the returned reference | original pending turn received the fixture checkout for 3248 |
| Try the closed turn | rejected, 0 additional signatures |

`verify.py` exports `verify(kit_dir, project)`, using the project only to
read the pinned sales bundle. Import the candidate agent kit before installed
dependencies in a temporary working directory. This checks a deterministic
ReAct tool call and reply path, not live model selection, settlement, or
concurrent duplicate calls. No application restart or production file update.

## Customer-experience miniapp route

`store-presence/visitors.js` submits the operator's “손님 입장 체험” form to
`POST /api/test-a2a`. On the live installation this is a real A2A message,
not a dry run. No production test message was sent.

`verify_miniapp.py` exercised the installed miniapp POST route on Aquarium
with an in-memory HTTP client, fake A2A transport, deterministic tool
selection, the new kit pair, pinned sales handler and mock signer. Both
requests returned HTTP 200. The stock inquiry produced no checkout; the
B-grade tea request produced one mock signature, and the miniapp returned
the fixture checkout at 3248 credits. This is not a live UI click, real
LLM selection, or an observation of the production process loading new code.
