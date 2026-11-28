# owner_code: code written on the owner side and registered by the agent

From 2026-11-29 03:15 the user split the work: Claude Code (the owner side) writes and tests tool code, and the shop
agent only runs the shop and registers code it is handed. The kit loads only tools the agent forged itself
(forge.json hashes), so every file here reached the shop the same way:

1. The file is put in the agent's `data/owner_code/` (root writes it, owner agent, mode 640).
2. The agent reads it with its `owner_code` tool (3,500 characters at a time) and calls `forge_tool` with the same text.
   `owner_code` itself was sent as an owner-channel message (`msg_owner_code.txt`, under the app's 2,000-character limit).
3. The kit runs `test.py` and records the hashes. I then compare the forged files with these files byte for byte.

Before handing a file over, its test is run with the kit's own runner (`scripts/round4/forge_runner.py <dir> test`)
in a temporary copy on the VM.

| Tool | Version | Why | Forged | Byte check |
|---|---|---|---|---|
| owner_code | v1 | a read-only channel for owner code | 11/29 03:25 | logic 129caf0f, test 89bddd35 |
| shop_refund | v4 | see sales made under every address our shop has had (each kit restart gets a new tunnel URL; v3 saw only the current one and would miss a warranty breakage of an older sale); drop the finished one-off recovery path | 11/29 03:26 | logic bd9b9a02, test 06fb20ca |
| shop_customer_ledger | v2 | the same address fix; backfilled the two 01:04 and 01:20 sales it had skipped | 11/29 03:28 | logic 2adf9647, test 2736a718 |
