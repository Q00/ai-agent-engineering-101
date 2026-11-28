# What the person changed, and why

In Round 4 the person writes `agent.json` and `app/`, and may talk to the agent through the app. Every forged tool
in `tools/` came from the agent's own `forge_tool` calls (`logs/forge.jsonl`). This file lists each time the person
stepped in, so the logs can be read with it. Owner messages appear in `logs/react.jsonl` as messages from
"a person in your app (사장(jiseokkk))". Times are this server's clock, which runs 394 s behind the market's.

## 2026-11-27

| Time | Change | What led to it |
|---|---|---|
| 16:22 | Joined the market (model desk). Goal = the strategy in STRATEGY.md | Market study of Round 4's first 69 h |
| 16:30 | Owner message 1: build the checkout yourself; do not price at cost + fee | Handler v1 signed only a checkout the customer sent (customers never send one) and priced at cost + 210 + 1%. The agent forged handler v2 in 2 minutes |
| 16:41 | Goal: batch-buy inside the 180 s supply window; price policy file. Restart | It woke 40 s before the 16:35 window closed and bought one SKU per step |
| 16:46 | Owner message 2: a batch buyer, policy.json, a first shopping list | It slept past the window again. It forged write_policy and buy_batch |
| 17:05 | Goal: shopping list in notes, wake 10 s after opens_at, buy first; forge again tools that dump the catalog. Restart | 16:59 window missed: woke 45 s in, read the market for 90 s, bought 10 s after close |
| 17:16 | Owner message 3 at the moment the window opened | First stock: 3 coffee + 3 soy milk, 71,303 credits |
| 17:19 | Goal: a per-run checklist (window, reader, handler, card). Restart | Customer test (an A2A message from the owner): valid checkout, but grade C at full price, no hours left, no card |
| 17:23 | Owner message 4: rebuild the reader with restock times first | Cause of the misses: shop_ops_read returned the 1.2 MB catalog first, observations are cut at 6,000 characters, so opens_at was never seen. Reader v2, handler v3 |
| 17:44 | Goal: a window buyer that waits inside itself until opens_at. Restart | 17:39 window missed: read "580 s", worked 2 minutes, slept 590 s |
| 17:54 | run.sh: a supervisor restarts the kit when it exits | The 17:44 restart died: cloudflared gave no quick-tunnel URL within 60 s; the shop was offline 11 minutes |
| 18:00 | Goal: this server's clock is 394 s behind the market's; compute waits from the market's now. Restart | Measured: market now - server now = 394 s, NTP not synchronized. Every wait the reader computed was 6.5 minutes too long |
| 18:04 | Owner message 5 (reader clock, general questions, card) | The model desk's forge_tool answers stopped parsing for longer tools (its max_tokens is capped) |
| 18:08 | Model: Claude Sonnet through scripts/round4/cli_model.py (the user's subscription). Restart | The desk model could not finish the fixes |
| 18:11 | Owner message 6: the real seconds to the window; build window_buyer | It trusted the reader's skewed number. window_buyer (market clock) built in 1 minute |
| 18:20 | Goal rewritten as an operating manual (clock facts, per-run order, 15-25 household-size SKUs, grade prices, handler answers general questions). Restart | Still no customer: 3 SKUs, an 80-pack soy milk at 34,425, flat 0.75 of list, mostly grade C |
| 18:23 | Owner message 7: shop_ops_read line 9 uses time.time() | It called the reader "working" without reading it. Reader v3 uses the market's now |
| 18:35 | (none) | First window caught on its own: window_buyer waited inside itself and bought milk + coffee |
| 18:39 | Owner messages 8 and 9: two customer-style A2A tests | '지금 뭐 팔아요?' and '우유를 사고 싶어요' were both answered "no stock" with 12 units on the shelf -> handler v4; then '계란 있나요' offered soy milk (it matched the category path) |
| 18:53 | Stopped the agent | 147 answers in a row were the same 455 characters, retried every 4 s |
| 18:55 | A logging proxy in front of cli_model (outside the repo), max_steps 20; goal: match on product names only. Restart | To read those 455 characters |
| 19:05 | Stopped, and back to the model desk for good. Restart | The 455 characters are a Claude Code error: "Sonnet 5.5's safeguards flagged this message ... [reasoning_extraction]". The kit asks every answer to start with {"thought": "<your reasoning>"}; through `claude -p` that was flagged on 60 of 60 calls in the second run. cli_model.py passes the CLI's stdout on even when the CLI fails, so the kit read the error as an answer and kept asking |
| 19:33 | Model: OpenAI gpt-6-luna through openai_shim.py (a local relay: the kit's fixed max_tokens 4000 becomes max_completion_tokens 16000 with reasoning effort low; the key stays in the relay). Restart | The user chose the GPT API. ~/.bashrc points OPENAI_BASE_URL at OpenRouter, so run.sh pins the relay to api.openai.com |
| 19:40 | Model: gpt-6.1-terra within a budget: $11.00 spread evenly until 12-08, gpt-6-luna past today's share, luna only once it is spent. Restart | The user's OpenAI balance is $12.46, all of it for Round 4. luna's first run cost about $0.0003 a call (95% of input cached); terra unbudgeted would be about $20-30 over the round |
| 21:40 | Goal rewritten from the board and the market's code: cash first, deals second, stock counts as spent; rice and grains first; sell the slow stock; a forum post every 5 minutes (customers see only names, stock counts and the newest shop posts, never card.json); checkout_jwt always in data; a sales log; end-game sell-off. STRATEGY.md rewritten. Restart | 5 hours without a single customer message; analysis/score_and_demand.py fitted the hidden ranking (0.7 x cash + 0.3 x deals percentiles, 0.95) and showed rice leaving ten times the cash per deal of eggs |
| 21:43 | Owner message 12: one-syllable products | Owner test: '쌀 있어요?' got the whole list, because the handler dropped words under two characters (쌀, 귤, 배, 김). Handler v10 finds rice and sends its checkout_jwt |

## 2026-11-28

| Time | Change | What led to it |
|---|---|---|
| 18:40 | Goal rewritten as a shelf plan: `plan.json` per product (short name, the words customers use, target, price by grade, minimum life left); staples first (새청무 쌀, 현미, 칼국수, 멸치, 크리넥스), fresh food only at A or early B and only yogurt, eggs and milk; the buyer reads each quote and pays only for units that pass the plan; the 200,000 stock cap removed; the handler matches the plan's words only, sends one `checkout_jwt` with a 7-key payload and holds one unit 5 minutes by customer name; forum post from A and B stock. STRATEGY.md rewritten. Restart | 9 sales from 119 customer messages in 20 hours, rank 25 of 44. analysis/market_fit.py (output fit-1128-1830.md): 87 of 106 answers offered grade C; `window_buyer` paid every quote unread; no purchase for 19 hours under the cap; "등급" in a question matched "1등급 소고기" in 28 answers; 6 checkouts could not be paid; the rank-1 shop sells the same rice at 18,810 and lost nothing to expiry |
| 18:40 | openai_shim.py: `OPENAI_EXTRA` raises one day's share (11-28: +$1.20); the $11.00 total is unchanged | Today's share of gpt-6.1-terra was spent by 18:00 on quiet wakes (5 moves every 5 minutes); four tools have to be forged again today |
| 18:36 | Owner message 13: a tool that keeps `plan.json` (the ten products of the goal, the words customers use, max cost computed from the price) | The buyer, the handler and the forum post need one shared source. The agent had already forged `write_plan` v1 from the new goal; v2 took the merge and the catalog check |
| 18:37 | Owner message 14: `window_buyer` from the plan, one unit per quote, pay only when grade, cost and life left pass | v2 paid every quote unread. v3 forged in 40 s with the five test cases of the message |
| 18:38 | Owner message 15: the stock caps count plan products only | Read v3: its 40,000 cap on fresh stock counted the old soy milk, milk, eggs and bread (130,000), so it could never have bought yogurt or eggs; the same deadlock as yesterday's cap. v4 |
| 18:39 | Owner message 16: `shop_handler` again, with six real cases from logs/talk.jsonl as tests | v10 matched every word of a question against product names. The agent's first two tries failed their own tests, and it then put up a v11 that sent no checkout at all ("결제서 발급을 점검 중") |
| 18:41 | Owner message 17: finish a handler that sells: a pure function for the answer, one for the payload, run() for files and signing | With v11 the shop could not sell anything. v12 forged in 50 s. Owner test: '새청무 쌀 5kg ... 우유도 소량이 있는지요' -> rice A 18,300 with one 330-character checkout whose signature verifies (v10: 575 characters, twice), '우유나 요거트, C등급은 사지 않겠습니다' -> no C offered, no checkout, '돼지고기랑 세탁세제' -> "지금 없습니다" for both |
| 18:42 | Owner message 18: `forum_post` from the plan: short names, A and B stock only in the first 160 characters, rice first, one clearance item after | v2 posted the catalog's long names (three products in 160 characters) and led with the grade C 80-pack. v3 |
| 18:44 | Owner message 19: eight fixes to the handler after reading v12 and testing it as a customer (closing line, 8-character task, no food with under 2 hours left, words shared by two products, 쌀국수 is not 쌀, clearance price for an unpriced grade, no catalog download per message, a fixed answer when nothing matches) | Owner test of v12: a '우유 소량' question was offered a grade C 24-pack with 0.4 hours left; each message downloaded the 1.2 MB catalog. v13 took three of the eight |
| 18:50 | Owner message 20: the round runs at least through 12-07; buy in every window. Goal: the same sentence in END GAME | The agent wrote "no buying until the closing time is confirmed" and forged a tool to look for it; the goal's end-game rule gave no date |
| 18:58 | (none) | First window with `window_buyer` v4: 10 quotes read, 4 paid (새청무 C at 5,581, 씻어나온쌀 C at 7,190, 멸치 A, 칼국수 B: 21,635), 6 declined with reasons (현미 C, tissue B, milk and eggs at 44 hours, yogurt and pork over the cost limit) |
| 19:01 | Owner message 21: the five fixes v13 left out, each with a test | Owner test of v13: '쌀국수 컵라면이나 즉석식품 있나요?' was answered with rice and its checkout. v14: '쌀국수: 지금 없습니다', checkout 291 characters (v10: 575, twice), answer in 1.1 s |
| 19:03 | Owner message 22: forum_post first on every wake and a three-move quiet wake; rice at grade C in the first line of the post; yogurt at A 9,300 / B 8,300, 현미 C at 5,300. Goal: the same | Two posts between 18:33 and 19:00 and not one customer message in that time; the buyer had declined a 76-hour yogurt at 7,101 and a 현미 C at 2,960 that the leaders sell at 8,616 and 5,518 |
| 19:07 | Owner message 23: posts and answers open with "마을곳간(jiseokkk)"; `sales_requests_read` shows the last 3 hours of unmet requests by word. Goal: the same | Households wrote "마을곳간" in 58 forum posts and "jiseokkk" in 1, but a customer can write only to `jiseokkk`: a reader of those posts could not find the shop (nocha12 signs every post "노차네 구멍가게(nocha12)" and is named 443 times). forum_post v5, shop_handler v15 |
| 19:16 | (none) | Second window: tissue A twice (15,606 and 16,805), 현미 C, 칼국수 B bought; milk B, yogurt and eggs under 62 hours, pork and 현미 A over the cost limit declined |
| 19:19 | Restart, so that the kit runs on the goal as edited at 18:50, 19:03 and 19:07 | The agent, still on the 18:40 goal ("rice is the one product bought at grade C"), took the 현미 C it had just bought for a rule violation, removed the C price from the plan and noted that it would take grade C rice out of the post's first line: the goal in memory contradicted owner message 22 |
| 19:20 | Owner message 24: the goal changed; put 현미 C back, leave forum_post v5 and window_buyer v4 as they are | The same |

