# meshkit.transaction-contract/v1 (as used here)

The wrapper has three keys. Nothing after sealing changes it; later events refer to it by `contract_id` and `hash`.

| Key | Content |
|---|---|
| `body.schema` | `meshkit.transaction-contract/v1` |
| `body.contract_id` | id of the deal; also the ledger `txn` id |
| `body.parties` | `{user, seller}` |
| `body.offer` | `{item, sku, grade, qty, total, currency}`; the payment layer reads `total` |
| `body.negotiation_hash` | sha256 of the canonical `{"turns": [...]}` of `negotiation.json` |
| `body.agreed_at` | time of the seller's accepting reply (epoch seconds) |
| `hash` | sha256 of canonical `body` |
| `auth_tags` | `{user, seller}`: HMAC-SHA256 of canonical `{"party", "contract_hash"}` with the demo platform key |

Canonical JSON: `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)` in UTF-8 (`mock_payment.canonical`).
The HMAC key is the demo key in `mock_payment.py`. It authenticates and detects changes; it is not a signature and gives
no non-repudiation.
