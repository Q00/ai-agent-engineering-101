# ERC-8004 identity registration: CONFIRMED

This continuation supersedes the status in the preserved historical `RESULT.md`; the initial aborted `preflight.json`, initial RED/GREEN receipts, metadata and discovery evidence remain unchanged.

- Chain: Maroo testnet **450815**; registry `0x8004000000000000000000000000000000000001`, resolved through official Agent precompile `getParams()`.
- Agent ID: **31337**.
- Owner and agentWallet: `0x8677be9b47622ab64B74c25F56bac5777F2A0cE2`.
- Transaction: `0xdd9bd3e7cbd38385f3c82c6aaeb3ef80f887d78dfd25082f2d0e01f5c7f4cf54`.
- Explorer: https://explorer-testnet.maroo.io/tx/0xdd9bd3e7cbd38385f3c82c6aaeb3ef80f887d78dfd25082f2d0e01f5c7f4cf54
- Receipt status **1**, block **24137849**, canonical block hash `0xde90a05fdda497d296674101f6a79344e8ae5172b509c198a4b2f0f2d3557597`.
- Actual gas **585097**, effective gas price **9000000000000 wei**, actual fee **5.265873 tOKRW** (5265873000000000000 wei).
- Gas limit **702117**; maximum fee **6.319053 tOKRW**, below amended **7 tOKRW** operational cap. No arbitrary gas-price reduction or cap overrun.
- `Registered` event owner/agentId/URI, `ownerOf`, exact `tokenURI` bytes and decoded original metadata all matched. `getAgentWallet` and `getMetadata(id,"agentWallet")` both match the existing shop wallet.
- Agent precompile fully paged lookup returns `[31337]`; registry owned-token balance is **1**. No index delay observed.
- Receipt-height reads and a separate current-state readback matched. RPC finalized height **24137867** covers receipt height and canonical block-by-height hash matches receipt. Latest/pending wallet nonces are both **1**.

## Compatibility issue resolved, not bypassed

The initial four-byte runtime search was a false negative: `getAgentWallet(uint256)` hashes to **0x00339509**, and the compiler stores its leading-zero selector using **PUSH3 0x339509** rather than the four raw selector bytes. Actual `eth_call` succeeds. The registry still reports `preinstall-1.0.0`.

Official Maroo documentation explicitly specifies ERC-8004 v1 registry semantics, default caller ownership/wallet, ERC-721 views and the official `@maroo-chain/viem` ABI:
https://docs.maroo.io/en/concepts/agents/erc-8004-identity-registry

The official npm `@maroo-chain/viem`0.5.0 bundle was retrieved from https://registry.npmjs.org/@maroo-chain/viem/-/viem-0.5.0.tgz . `viem-package_dist_revokeFeedback-DeWpQU48.mjs` lines289–312 specify `Registered(uint256 indexed agentId,string agentURI,address indexed owner)`, used for receipt decoding. `compatibility-resolved.json` records source hashes and optimized-selector evidence. The older exploratory `v1-interface-evidence.json` empty `files` list reflects a filename filter that missed bundled MJS; the subsequent official bundled sources and compatibility receipt resolve that discovery limitation. Upstream v2 source is not claimed as verified deployed source.

## Authorization, preservation and scope

The user authorized identity registration. The parent selected an amended operational maximum of7tOKRW after the initial0.1tOKRW abort; this is not represented as a new quote from the original user. `amended-preflight.json` and `transaction-intent.json` explicitly retain that provenance and the original preflight SHA256 `c4ae2aa75ba6c9ed39b637c7f57a3dd586af39ef98aea7b083fea21b288642b1`.

`transaction-intent.json` binds exact chain/registry/value0/calldata/calldataHash/nonce/gas/gasPrice before signing. `signed-hash.json` was persisted before one broadcast. The existing private key was read only in-process for this exact transaction; no key generation, key output, raw signed transaction persistence or other transaction occurred. The signed hash journal retains its original conservative pre-broadcast RESERVED_UNKNOWN label as immutable phase evidence; `broadcast-ack.json`, `receipt.json` and `verification.json` resolve its actual outcome to CONFIRMED. Never repeat registration to rewrite a journal status.

Public `/api/agents` and the actual A2A1.0 card were checked before writing and after confirmation: the exact existing `kimchyoungman` shop owner/card remain registered. No duplicate market join, live process stop/restart, live configuration/tool/bootstrap/notes/card/launcher/wallet write, ownership transfer, metadata update, MAWS/AA/PCL policy, attestation or revocation occurred. All task artifacts stay under `erc8004_registration/`; the operations skill was corrected separately to prevent the selector false-negative recurrence.

## Verification artifacts

- `receipt.json`, `transaction-readback.json`, `verification.json`, `independent-readback.json`: exact successful transaction and independent public RPC readbacks.
- `amended-preflight.json`, `transaction-intent.json`, `signed-hash.json`, `broadcast-ack.json`: durable separate phases.
- `register_once.py`: operational prepare/send/verify helper. Its send path fails closed if an intent already exists; do not run send again.
- `intent.py`, `test_intent.py`: amended7tOKRW guard, real estimate accepted and one-wei-over rejected; `cap-amendment-red.txt`/`cap-amendment-green.txt` retain RED→GREEN.
- `receipt_guard.py`, `test_receipt.py`: official event decoding and fail-closed owner/URI/emitter/status/duplicate tests; `receipt-red.txt` and `registration-tests-green.txt` retain RED→GREEN. Combined suite: **3 tests PASS**.
- `resolve_v1.py`, `v1-interface-evidence.json`, `viem-*.mjs`, `compatibility-resolved.json`: exploratory and authoritative interface evidence, with the filter/selector limitations above disclosed.

Identity control is proven for this key; human identity, commercial trust, performance and spending restrictions are not attested. Public trycloudflare endpoint availability is not permanent; a future URI change would require separate authorization.
