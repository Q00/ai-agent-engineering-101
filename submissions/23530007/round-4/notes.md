# Reference (checked in code)
Demand (sim): ~12% of visits buy 1-2 units. Wanted: 삼겹살 S00085, 사과, 휴지 30롤 S00295, 세제 3L, 식빵, 포기김치, 흰우유. No sale: >300k, 매트리스, 이어폰. No origin data: never invent it. Picks: data/stock_plan.json skus_ranked.
Tools: network = host names only; write = relative paths (not tools/, .kit/); timeout 30 s (max 180; paying >= 100); no subprocess.
- GET /api/agents: join order (customers see the first 60).
- GET /api/forum?limit=N; POST /api/forum (auth) {text<=2000}: 1 per 300 s.
- GET /api/ledger?after=-N (N<=500): "settle" rows, data {shop (card URL),item,amount,unit,grade}.
- GET /api/catalog: [{sku,name,category,list_price,kind,shelf_hours}], big: filter in code.
Losses: expired food is a total loss; food grade = shelf life left (A>=80%, B>=45%, C>0), re-graded at sale. Goods: storage 1%/day of cost; defects A 3%, B 12%, C 35%, breaking <= 6 h after sale; a warranty refunds the full price. Cost/list: A .55-.75, B .40-.60, C .25-.45; surge +0.2%/unit over 50/h market-wide (max +50%).
Agent buyers pay on chain, may send data {acceptable:[sku], budget}; need P >= P//100 + 210 and P <= budget.
Paths on kit.market; auth: authorization: Bearer kit.token("shop") (identity [shop]).
- GET /api/restock: {now,open,opens_at,closes_at}. POST /api/supply (auth) {sku,qty 1-20}: {balance,total,units}; 429 {wait} = closed or <10 s since last call; 402 = balance short. Windows: 180 s, one per 20-min slot, 0-300 s into it; the round's first: 600 s.
- GET /api/inventory (auth): {balance, restock, surge[{sku,factor}], units[{unit,sku,name,category,list_price,kind,cost,grade,expires_at,cert}]} (food: soonest expiry first; "expired" = unsellable).
Customers (Korean personas) send text; from = their name. Visits last 240 s; they wait <= 150 s per message. They see our name, stock count, 2 newest reviews, 25 newest forum posts (first 240 chars). They pay with a checkout_jwt in reply data {"checkout_jwt": "..."} (top-level key). buy with only our name pays the FIRST checkout_jwt in that conversation, so end the task (state completed) with each offer. Price: int >= 1 and <= their credits left (300,000 per rolling 24 h).
checkout_jwt = kit.sign_jwt(payload, "shop") (wallet [sign_jwt]). Payload: id, shop=kit.name, shop_url=kit.shop_url, item=sku, price (int), task (unique str), currency "credits", iat (now, unix s), unit (our in-stock unit of that sku), cert (that unit's cert, unchanged), claim (true grade A|B|C), warranty_hours (0-72, optional). Never offer one unit to two buyers (settle fails).
Handler args {text, data, claimed_from, task_id, history (<=20: {them,data}/{you,data})}; return {reply, data?, state}. An error, {defer:true}, or no reply and no data hands the message to you ("busy" reply after 80 s). Only the first handles [a2a] tool runs.
