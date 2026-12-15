# Transaction evidence candidate — provenance, replay and on-chain boundary

**Human-authored offline reference, not a generated production tool or deployment.**
No live bootstrap/profile/agent.json/runtime/generated-tools edits, process control,
wallet/key creation, signing, transfers, publication, or model calls were performed.
The live `kimchyoungman` shop is not represented by the public example below.

## Authoritative source found, and the precise remaining schema gap

Pinned course source:
[`week-13-en.html` lines 713–735](https://github.com/Q00/ai-agent-engineering-101/blob/edddee6d96d234c2e87b464851e58a0634f15c30/week-13-en.html#L713-L735).
The Korean counterpart says the same at lines 714–736. This is the official
**executable lecture example**, not a separately published JSON Schema document.
Its canonical `meshkit.transaction-event/v1` event has exactly:

```text
schema, event="settled", contract_id, contract_hash,
amount, fee, settled_at, platform_auth_tag
```

There is **no event_id**, currency field, duplicated conditions, checkout_hash or
transaction hash in that example. Do not silently add these to its signed body.
`contract_hash = sha256(canonical(contract.body))`;
canonicalization is sorted compact UTF-8 JSON with `ensure_ascii=False`.
`platform_auth_tag` is HMAC-SHA256 of the canonical event **excluding that tag**.
It proves shared-key authentication/integrity only, **not third-party nonrepudiation**.
This candidate supports an exact nonnegative-integer monetary subset, rejecting
floats/bools; it does not import the lecture's floating-point 3% mock fee algorithm.
Actual unit/scale and fees must come from the authentic path adapter.

**The complete `meshkit.transaction-contract/v1` definition remains unresolved.**
W13 consumes wrapper `body/hash/auth_tags` and body `schema/contract_id/offer.total/
parties.seller`, but does not specify all contract fields. We do NOT invent the
rest or label a partial validator official full compliance. Source archaeology:

- `Q00/meshkit` commit `44a364c03c5651d260c5b11fc06ce5747d8ac252`:
  all 158 selected text-source files scanned; neither literal found.
- Course commit `edddee6d96d234c2e87b464851e58a0634f15c30`:
  477 selected text-source files scanned; both literals occur only in W13 KO/EN.
- Current W07/W08/W11 lecture/available assignment files inspected; all 14 GitHub
  historical revisions of `week-07.html` and `week-11.html` fetched and searched:
  neither schema literal found, zero fetch failures.
- Archive URLs/hashes, matching source snapshots, extracted example, exact field
  fixture, historical per-version URLs/hashes, and live source readbacks are in
  `evaluation/transaction-evidence-sources/`. The first text snapshots were saved
  through Windows text I/O; original archive member hashes and saved-artifact
  hashes are separately retained, not assumed identical newline bytes.

Needed from the original teaching material: the **full canonical contract body /
wrapper definition and an authentic original contract→checkout mapping**. The
lecture's reference to an earlier W7/W11 schema does not itself supply those bytes.

## Implemented reference modules

- `transaction_evidence.py`: explicit-new SQLite journal initialization, serialized
  append, immutable UPDATE/DELETE triggers, exact raw contract/event bytes, source
  references, separate local metadata and per-row hash chain. Failed append rolls
  back. Same source+bytes is idempotent; conflicting source bytes fail closed.
- `transaction_replay.py`: independently recomputes the writer's chain, verifies
  raw hashes, original contract-body hash and event binding; read-only CLI export
  preserves raw bytes as base64. It imports no writer code. The writer invokes
  this common validation oracle before commit; this is not independent formal
  proof or two unrelated validator implementations.
- No official event ID exists: canonical complete-event digest is only a **local
  dedupe key**. A second source mirror is appended as provenance without doubling
  unique event count. Distinct settled event content for one contract is ambiguous
  and rejected, not interpreted as a second payment. Sequence is append order,
  **never sorted by `settled_at`**. Same contract ID with another body hash fails.
- `observe_unknown` preserves original ambiguous source bytes without making up a
  contract_id or writing a fake official event. Missing mappings remain UNKNOWN.
  `settled_count` in raw replay counts distinct **observed settled-shaped events**,
  not authenticated live market successes; authentication and live-linkage status
  are separate, explicit outputs.
- Caller-retained `expected_head` is mandatory. A head stored beside the journal
  is not an independent rollback anchor. SQLite triggers prevent ordinary edits,
  not a privileged attacker. Retain heads in an independently trusted store if
  deletion/whole-state rollback must be detected; no on-chain head was posted.
- `chain_evidence.py`: read-only signed native EVM transaction verification,
  secp256k1 sender recovery, keccak tx hash, protected chain ID, explicit expected
  signer/recipient/value/data, receipt success/from/to/hash, canonical-height
  block match, confirmations, finalized-height and freshness predicates. Legacy
  signed RPC fields can be RLP-reconstructed **without signing**; recomputed hash
  must match. RPC normalizer supports type-0 only; direct signed-byte verifier
  supports legacy/EIP-2930/EIP-1559. Other paths fail closed. No token/log adapter.
- `transaction_context.py`: bounded deterministic model-context projection with
  source refs/content hashes, append seq, occurrence time, amounts/units,
  expected-binding hash, chain predicates and missing-proof list. It does not put
  raw signed material, auth tags or private state into the model context. Persist
  full source artifacts outside the context; retrieve them by exact digest when
  needed. Payment remains UNKNOWN / `READ_ONLY_RECONCILE`, spend_authorized=false.

## Actual public chain evidence exercised — not our sale

Public R4 ledger **seq 202**, order `o-5033e0a30e0f`:

- transaction `0x55b049eceaa57779eac6def0332ca8d1791eaed053ab1d249e42bc18566bd808`
- actual chain ID **450815**, native tOKRW, `credit_wei=1000000000000000`
- recovered signer matches public buyer join seq188:
  `0xC6DF24A584DA848Bb90B32Ac6b64f5E3F718EB57`
- recipient matches public shop join seq3:
  `0x70E708A7264E1F4E98ACB3D313BE1815841FD616`
- receipt status `0x1`, mined block `0x1704245`, canonical height hash
  `0x9f3278f035e78ff942e52a02e3dd20b7a503bdf93d1ab16011004829f99ebea2`;
  captured finalized height `0x1704394` covers it.
- transaction calldata is exactly the base64url-decoded public checkout_hash:
  `0x17bd94d7d01234ef9bee9769723c06cbf911d748a943b3fe4c1dace9c523089e`.
  This is a **checkout anchor, not proven canonical-contract hash**.
- Critical amount finding: public gross `amount=17710`, `shop_fee=387`;
  actual shop transfer is **17323000000000000000 wei**, i.e. observed net
  `(17710-387)*credit_wei`, NOT gross `amount*credit_wei`. The gross predicate
  initially failed, preserved in `green-real-chain.txt`; the specimen regression
  now explicitly tests the independently recorded net amount. This observation
  is NOT a general fee schedule or permission to infer other paths.

RPC readbacks use only allowlisted read methods. Initial Python-UA requests failed;
normal browser User-Agent succeeded. `eth_getRawTransactionByHash` returned JSON-RPC
`-32601`; existing signed v/r/s transaction reconstruction recovered the authentic
sender and exact tx hash instead. Original failures and recovery outputs remain.
The canonical block was separately queried **by height**, not merely by hash.

Result: `VERIFIED_NATIVE_TRANSFER_CHECKOUT_ANCHOR` for the **captured public
specimen**, with `settlement_verified=false`. Fee transfer, original contract,
checkout JWT/receipt signature, own sale and complete market settlement joins
remain unverified. RPC inclusion/finality is trusted endpoint testimony, not a
locally verified Merkle/consensus proof. A key signature does not prove human
identity, truth of an agreement, physical delivery, quality or a defect.

## Reproduction and handoff

```bash
.venv/Scripts/python.exe strategy_candidate/verify_transaction_evidence.py
# Existing journal: caller must supply its independently retained exact head.
.venv/Scripts/python.exe strategy_candidate/transaction_replay.py JOURNAL.sqlite --expected-head HEAD
```

Executed receipt:
`evaluation/transaction-evidence-runs/OFFLINE-20261124T103116Z-f4f443c8/receipt.json`.
**11 focused tests and 35 total strategy tests pass**, including fixture shape,
raw bytes, integer precision, hash/amount/condition tamper, immutable sources,
mirrors, distinct-result ambiguity, append order, truncation/rollback, unknowns,
HMAC failure, EIP-155 public signed vector, actual captured chain signature/net
amount/checkout anchor, wrong identity/chain/value/data, failed/pending receipt,
reorg/finality/staleness and new-process byte-identical replay.
No overwrite of the parent's `verify_all` receipt; root-wide readiness suite is
not claimed by this focused runner. Initial red/failure artifacts are retained.

**Future supported-boundary instructions for the parent (not applied live):**
1. Keep agreement→fulfillment→verification separate. Fetch complete canonical
   contract schema/original immutable wrapper before claiming schema compliance.
2. Give the model the declarative evidence/context contract and independent
   positive/negative predicates. The model must author observability logic/tests/
   permissions through the **official forge_tool**. Do not install/import/copy this
   human candidate into production tools or fabricate forge records.
3. An authenticated read-only adapter supplies expected signer/chain/recipient/
   exact amount/data/checkout and source references, never customer text. Preserve
   exact signed checkout/market receipt bytes. Bind the original contract hash to
   that exact checkout; neither a new local UUID nor a nearby-time join suffices.
4. Capture tx+receipt, canonical-by-height block and finalized readback, including
   fee tx where required; retain missing evidence and UNKNOWN liabilities. Never
   trigger blind repay, TTL release, refunds or signing from this projection.
5. Persist raw immutable provenance → verify → append → bounded digest/context →
   next decision. Reorg or missing proof invalidates the decision predicate, not
   the original historical record. Append a new observation, never rewrite it.
6. Integrate only after parent review through the supported bootstrap boundary.
   The live nickname remains `kimchyoungman`; no live context update is claimed.
