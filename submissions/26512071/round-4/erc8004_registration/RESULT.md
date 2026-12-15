# ERC-8004 registration: NOT SUBMITTED

Read-only preflight on Maroo testnet chain 450815 resolved the official registry through Agent precompile `getParams()` to `0x8004000000000000000000000000000000000001`. Registry has 10,398 bytes of runtime code and reports `getVersion() = preinstall-1.0.0`.

- Owner/shop: `0x8677be9b47622ab64B74c25F56bac5777F2A0cE2` (`kimchyoungman`).
- Both indexed `getAgentIds` (complete empty page) and registry `balanceOf(owner)` returned zero: no existing owned identity found.
- Balance: 5,000 tOKRW; latest/pending nonce both zero at preflight.
- Exact `register(string)` with canonical base64 JSON data URI simulated via `eth_estimateGas`: 585,097 gas.
- RPC `eth_gasPrice`: 9,000,000,000,000 wei/gas.
- Estimated gas cost: **5.265873 tOKRW**. A 20% gas-limit margin is 702,117 gas, bounding legacy gas cost at **6.319053 tOKRW** at this gas price.
- This exceeds the delegated agent-selected **0.1 tOKRW** safety budget. No signing or broadcasting was attempted; no keys were read and no wallet was created. A higher gas allowance requires parent/user resolution, not automatic price lowering or cap widening.

## Compatibility limitation

The latest ERC-8004 draft and upstream IdentityRegistryUpgradeable source document `getAgentWallet(uint256)`, but the live preinstall runtime does **not** contain that selector. The retrieved upstream source reports version 2.0.0, not the live preinstall-1.0.0; it must not be misrepresented as verified deployed source. Before any resumed submission, obtain the exact deployed Maroo interface and supported wallet-binding semantics. `register(string)` selector exists and the exact call estimates successfully, but that alone does not prove latest wallet-binding support.

The Maroo public GitHub repository referenced by npm returned 404, as did the guessed source paths and explorer v1 source API. Official npm 0.1.0 supplies the Agent precompile ABI, which was used to decode full pagination and params. The latest standard ABI was used only for documented view methods and simulation, not for sending.

## Artifacts

`preflight.json` is the exact read-only result; `metadata.json`/`agent-card-snapshot.json` retain the proposed public metadata and actual public A2A 1.0 card. `discovery.json` retains runtime code, chain/params/balance/nonces. `official-*` are official npm precompile sources/ABI; `source-9347.txt` is upstream ERC-8004 source, **not verified deployed source**. `intent.py` is the tested identity-only payload/0.1 tOKRW guard; `test-red.txt` and `test-green.txt` preserve the RED→GREEN result. `discover.py`, `probe.py`, `preflight.py` perform public read-only discovery/simulation only.

No market registration, runtime code, production tool, agent configuration, bootstrap, notes, launcher, wallet or live process was modified. All new files are confined to this directory.

The proposed on-chain data URI itself is durable, but the advertised trycloudflare endpoint can rotate and would require an explicitly authorized metadata URI update later. Identity registration would bind an agent NFT to its controlling key, not verify a human, performance, commercial trust, spending limits, PCL/AA/MAWS protections, or complete nonrepudiation.
