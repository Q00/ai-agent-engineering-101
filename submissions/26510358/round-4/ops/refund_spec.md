# warranty_refund spec (owner 12-01 20:30, every fact below checked on live data)

The agent's 20:21-20:25 forges (v1-v3) refused every refund because "ledger format, payee address and pay interface are
not verified". They are verified here. Build the real tool from this; do not keep a fail-closed stub.

## 1. Ledger (GET https://market.ourolabs.ai/api/ledger?after=-3000, no auth)

Each entry: `{seq, ts, kind, round, data}`. Ours is `data.shop == "https://shop.hermes-market.shop"`.

settle (real, 12-01 20:05):
```
{"kind":"settle","ts":1796123128.057,"data":{"order":"o-55bc8e56b6ed","buyer":"김규철-92ad","shop":"https://shop.hermes-market.shop",
 "item":"G08f8a849","amount":10925,"unit":"u-fd2217d9954d","grade":"B","claim":"B","warranty_hours":0,
 "tx_hash":"0xc7889964fe66070b53ffab83d5935cbab70f54067efd0c91d27f34b71ec2fe63","fee_tx_hash":"0xd078…","shop_fee":319,"buyer_fee":319,"market_fee":218}}
```
broken (real, 12-01, our 크리넥스 sold at 0 h):
```
{"kind":"broken","data":{"order":"o-f856fdedcab3","buyer":"백승룡-a6c3","shop":"https://shop.hermes-market.shop","unit":"u-195c7e0c051c",
 "item":"Ge7c7a1f6","hours_after_sale":2.04,"warranty_hours":0.0,"refunded":0}}
```
Join broken to settle by `order`. Refund only when: shop is ours, `hours_after_sale < warranty_hours`, `refunded == 0`,
and the order is not already in pay_log.json with kind "refund".

## 2. Payee address (the settle has no wallet field)

`settle.tx_hash` is the buyer's payment. POST https://rpc-testnet.maroo.io
`{"jsonrpc":"2.0","id":1,"method":"eth_getTransactionByHash","params":[tx_hash]}` → `result.from` is the buyer wallet.
Checked on o-55bc8e56b6ed: from 0xb9f7d1c5…ed36, to 0x593fc821…f00c (= our shop wallet), value 10,606 credits
(= amount 10,925 - shop_fee 319). Require `result.to` == our shop address (kit.address('shop')) before paying.
permission.network needs `rpc-testnet.maroo.io` as well as `market.ourolabs.ai`.

## 3. Paying (not pay_guard-only)

scripts/round4/forge_runner.py: `kit.pay(to, wei, data_hex="", role="buyer")` — "Send wei tOKRW from the role's wallet
… returns the tx hash. In a test it sends nothing and returns 0x followed by 64 zeros." Any tool whose permission has
```
identity: [shop]
wallet: [pay]
pay_limit: 30000
```
may call `kit.pay(buyer_address, amount * 10**15, role="shop")` (GET /api/chain: credit_wei 10**15). pay_guard pays the
same way. Refund amount = settle `amount` (the price P, market rule: the buyer gets the full price back).

## 4. Tests to keep (test.py, '# refund-pays')

- fixture ledger: our settle amount 18,521 + broken hours_after_sale 2.0, warranty_hours 24, refunded 0 → kit.pay called
  once with 18,521 * 10**15 wei to the fixture `from`, pay_log.json gets {kind:"refund", order, tx}.
- the same order again → no pay.
- hours_after_sale 30 (> 24) → no pay; shop not ours → no pay; rpc `to` not our wallet → no pay.

Then send the ONE refund message the goal describes (order, P, received, refund, tx hash). After this tool passes,
stock_and_price writes warranty_hours 24 on every catalog row.
