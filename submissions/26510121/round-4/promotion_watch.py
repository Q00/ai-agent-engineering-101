"""Keep approved forum outreach moving through the existing official Shop agent."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict
from datetime import datetime
import json
from math import ceil
import os
import re
import sqlite3
import subprocess
import sys
import time
from urllib.request import Request, urlopen

from rank_watch import RUNTIME, get
from objective_watch import worker_lock
from shop import live
from shop.assortment import FAST_MOVER_SALES, market_demand, promise_allowed
from shop.demand import category_of
from shop.campaign import FORUM_GAP, campaign_terms
from shop.forum_outreach import (
    BROADCAST_GAP, INELIGIBLE_REPLY_RECHECK, MENTION_AGE, discovery_metrics,
    forum_reply_prompt, record_forum_reply, select_forum_reply,
)
from shop.presence import KST
from shop.store import Store


SHOP = "seochanit"
APP = "http://127.0.0.1:8800"
STATE = RUNTIME / "promotion-watch-state.json"
OPERATING_STATE = RUNTIME / "market-operation-state.json"
OPERATING_PID = RUNTIME / "market-operation.pid"
ROTATION_GAP = 20 * 60
PUBLICATION_RETRY = 135  # The official mini-app lets the Shop answer for 120 seconds.


def demand_focus(catalog, shops, ledger, buyer_posts, shop_posts, now):
    """Prepare a public-card priority and rotate posts across eligible current stock."""
    rows = shops["shops"]
    own = next(row for row in rows if row["name"] == SHOP)
    inventory = {sku for sku, count in own["stock"].items() if type(count) is int and count > 0}
    catalog = [row for row in catalog if row.get("sku") in inventory]
    metadata, sales, _, wanted = market_demand(catalog=catalog, shops=rows, ledger=ledger,
                                                posts=buyer_posts, own_shop=SHOP, now=now)
    recent = {sku.casefold() for post in shop_posts if post.get("author") == SHOP
              and post.get("role") == "shop" and post.get("round") == 4
              and type(post.get("ts")) in (int, float) and 0 <= now - post["ts"] < ROTATION_GAP
              for sku in re.findall(r"\bG[0-9a-f]{8}\b", post.get("text") or "", re.IGNORECASE)}
    # demand model v2: asks nobody served (6 h worth) and the market's recency-weighted pace join the ranking
    model = live.sku_demand()

    due = live.due_lift()                       # households due to buy a category in 2 h vs usual (model v2)
    category = {row.get("sku"): category_of(row) for row in catalog if isinstance(row, dict)}

    def weight(sku):
        row = model.get(sku) if isinstance(model.get(sku), dict) else {}
        return ((4 * wanted.get(sku, 0) + 2 * max(len(sales.get(sku, ())), row.get("sales_h") or 0)
                 + 3 * 6 * (row.get("unmet_h") or 0)) * due.get(category.get(sku), 1.0))
    ranked = sorted(inventory, key=lambda sku: (-weight(sku), sku))
    # Take the highest-demand SKU from each household use first, then fill unused slots.
    families = {}
    for sku in ranked:
        if sku in metadata:
            families.setdefault(metadata[sku][0], sku)
    priority = tuple(dict.fromkeys([*families.values(), *ranked]))[:6]
    # a price list names every item, so "not posted in 20 min" would empty this and stop the 6-min notices:
    # fall back to the top of demand (the list still leads with what was not posted lately)
    promote = (tuple(sku for sku in ranked if sku.casefold() not in recent)[:3]
               or tuple(sku for sku in priority if sku in inventory)[:3])
    return priority, promote


def due_at(posts, now, last_signal):
    """Apply the market gap to actual posts, with a shorter pending-request interval."""
    if not isinstance(posts, list):
        return None
    times = [post["ts"] for post in posts if isinstance(post, dict) and type(post.get("ts")) in (int, float)
             and 0 <= post["ts"] <= now + 5]
    if len(posts) >= 100 and (len(times) != len(posts) or min(times) > now - FORUM_GAP):
        return None
    own = [post["ts"] for post in posts if isinstance(post, dict) and post.get("author") == SHOP
           and post.get("role") == "shop" and post.get("round") == 4 and type(post.get("ts")) in (int, float)
           and 0 <= post["ts"] <= now + 5]
    latest_post = max(own, default=0)
    market_ready = ceil(latest_post + FORUM_GAP) + 1
    pending_ready = last_signal + PUBLICATION_RETRY if last_signal > latest_post else 0
    return max(market_ready, pending_ready)


def campaign_waiting(posts, sku, now, state):
    """Reserve the next forum slot for an active checkout-backed launch announcement."""
    if not state.is_file():
        return None
    active = campaign_terms(Store(state), "4", [sku] if sku else None, now)
    texts = [
        post["text"] for post in posts
        if isinstance(post, dict) and post.get("author") == SHOP and post.get("role") == "shop" and post.get("round") == 4
        and isinstance(post.get("text"), str) and post["text"].startswith("[마감임박]")
    ]
    for code, term in sorted(active.items(), key=lambda item: (item[1]["valid_until"], item[0])):
        mode = term["event_ref"].partition(":")[0]
        if mode not in {"conversion", "competitive"}:
            continue
        price = f"{term['price']:,} credits"
        end = datetime.fromtimestamp(term["valid_until"], KST).strftime("%m-%d %H:%M KST")
        if not any(all(value in copy for value in (code, price, end)) for copy in texts):
            return code, mode
    return None


# 12/2: rotate notice formats like the leaders; 12/3: a clearance list every third post moves stock nobody asks for
NOTICE_ROTATION = ("stock", "clearance", "new", "popular", "clearance", "deal")


def operator_text(slot, campaign=None, *, focus=()):
    if campaign:
        sku, mode = campaign
        return (
            f"승인된 판매 행사 게시 시각 {slot}. 감시기가 현재 게시 가능 간격과 기존 게시 여부를 확인했습니다. "
            f"sell_campaign에 sku={sku}, mode={mode}, activate=true를 넣으세요. "
            f"action=ready이면 wholesale_ops op=public_offer, sku={sku}로 판매 가격을 확인하세요. "
            "반환된 가격과 행사 가격이 같으면 post.text를 forum_ops에 refs=[]로 게시하고 카드를 갱신하세요. "
            "429이면 서버가 안내한 시각을 기다리세요. 실제 구매 수락·정산을 우선하세요."
        )
    angle = ("상품의 실제 쓰임새와 한 묶음의 기준가", "필요한 상품명과 시각으로 문의하는 방법",
             "재고 확인부터 같은 대화에서 결제까지 이어가는 방법")[slot % 3]
    if focus:
        # 12/2: one price list per post like the leaders, built and verified by the tool, posted as is (two calls)
        return (
            f"[긴급] 승인된 재고 안내 {slot}. wholesale_ops op=price_list, skus={list(focus)}, "
            f"mode={NOTICE_ROTATION[slot % len(NOTICE_ROTATION)]}를 호출하세요. "
            "action=ready이면 반환된 text를 한 글자도 바꾸지 말고 forum_ops op=post, refs=[]로 한 번 게시하세요. "
            "ready가 아니거나 notice_cooldown이면 아무것도 하지 마세요. 카드 갱신은 하지 않습니다."
        )
    return (
        f"승인된 포럼 운영 점검 {slot}. 실제 구매 수락·결제를 우선 처리하세요. "
        "sell_campaign의 경쟁가 모드가 등록돼 있으면 preview를 먼저 실행하세요. "
        "수수료·확인된 원가 후 마진이 남는 preview에만 같은 SKU로 activate=true를 호출하고 카드와 포럼 한 건에 반영하세요. "
        "그 외에는 새로운 구매 요청이나 바뀐 재고·가격을 확인한 경우에만 판매 안내를 게시하세요. "
        f"글의 초점은 {angle}입니다. 유통기한이 넉넉한 재고도 소개합니다. "
        "기존 글과 동일한 내용을 그대로 올리지 마세요. 재고·등급·가격을 공식 조회로 확인하세요. "
        "실제 적용 중인 할인에만 [마감임박] 표제와 실제 종료를 표시하고, 글에 수량은 적지 마세요. "
        "같은 가격의 실제 checkout이 준비된 범위만 할인하며, 미검증 환불 약속은 넣지 마세요. "
        "forum_ops의 refs는 []로 사용하고, 429는 서버 안내를 따라 대기하세요. 공개 피드에서 글 ID를 확인하세요. "
        "중복을 피하고, 성과는 확인된 고유 구매자와 정산 건수로 판단하세요."
    )


def notify(slot, campaign=None, *, text=None):
    request = Request(f"{APP}/api/chat", method="POST",
                      data=json.dumps({"user": "operator", "text": text or operator_text(slot, campaign)}, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json; charset=utf-8"})
    with urlopen(request, timeout=12) as response:
        return response.status


def checkpoint(now, path=STATE):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"last_signal": now}), encoding="utf-8")
    temp.replace(path)


def record_public_replies(store, posts, name, now):
    for post in posts:
        if (post.get("round") != 4 or post.get("role") != "shop" or post.get("author") != name
                or type(post.get("thread")) is not int or type(post.get("id")) is not int
                or type(post.get("ts")) is not int or not 0 <= now - post["ts"] <= MENTION_AGE):
            continue
        record_forum_reply(store, post_id=post["id"], thread=post["thread"], content=post.get("text"),
                           posted_at=post["ts"], now=now)


MOVER_WINDOW = 3 * 3600


def market_movers(ledger, own, now):
    """SKUs with at least FAST_MOVER_SALES market settlements in the last 3 h that we do not hold, while the restock
    rules would still let a new SKU in (cover below the hard limit)."""
    if not promise_allowed():
        return set()
    sales = Counter(r["data"].get("sku", r["data"].get("item")) for r in ledger or ()
                    if isinstance(r, dict) and r.get("round") == 4 and r.get("kind") == "settle"
                    and type(r.get("ts")) in (int, float) and 0 <= now - r["ts"] <= MOVER_WINDOW
                    and isinstance(r.get("data"), dict))
    held = own.get("stock") or {}
    return {sku for sku, n in sales.items() if isinstance(sku, str) and n >= FAST_MOVER_SALES and not held.get(sku)}


def choose_publication(catalog, buyers, posts, own, now, store, campaign, focus, movers=()):
    name = own["name"]
    seen = []
    if store:
        record_public_replies(store, posts, name, now)
        seen = [row["body"]["thread"] for row in store.memory("4", "forum_reply_confirmed", now, MENTION_AGE)]
        seen.extend(row["body"]["thread"] for row in store.memory("4", "forum_offer_rejected", now, INELIGIBLE_REPLY_RECHECK))
    reply = select_forum_reply(buyers, posts, catalog, own["stock"], shop=name, now=now, seen=seen, movers=movers)
    slot = now // FORUM_GAP
    recent_root = any(post.get("round") == 4 and post.get("role") == "shop" and post.get("author") == name
                      and post.get("thread") is None and type(post.get("ts")) in (int, float)
                      and 0 <= now - post["ts"] < BROADCAST_GAP for post in posts)
    # 12/2: 25 replies under customers' posts brought 0 contacts in 24 h. A reply to someone who did not address us
    # no longer takes the slot from a due root post (the market's front page) on our top-demand stock, but notices
    # and replies alternate: right after a notice of ours, a waiting customer request gets the next slot.
    # 12/2 evening: 28 replies to customers who had not addressed us drew 0 conversations (16 bought elsewhere),
    # while notices brought customers within minutes. Replies now go only to customers who addressed us or quoted
    # a rival price we undercut; those still alternate with notices. Every other slot is a notice (6 min, like
    # the leaders).
    if reply and not (reply.directed or reply.competitor):
        reply = None
    own = [post for post in posts if post.get("round") == 4 and post.get("role") == "shop"
           and post.get("author") == name and type(post.get("ts")) in (int, float)]
    last_was_root = bool(own) and max(own, key=lambda post: post["ts"]).get("thread") is None
    if (focus and not recent_root and not campaign and not (reply and reply.directed)
            and not (reply and last_was_root)):
        return "announcement", operator_text(slot, focus=focus)
    if reply:
        if reply.kind == "preorder":
            # Record the unmet demand and the promise: restock treats the SKU like a forum request, and the
            # customer's next visit hears first when it arrives (negotiation_bridge.promised_arrival).
            live.remember_preorder(reply.sku, now)
            if store and reply.author:
                try:
                    store.observe("4", f"promise:{reply.author}", f"{reply.sku}:{reply.thread}", now, now,
                                  {"sku": reply.sku, "at": now, "thread": reply.thread})
                except Exception:
                    pass
        return f"reply:{reply.thread}", forum_reply_prompt(reply, name)
    slot = now // FORUM_GAP
    if campaign:
        return "campaign", operator_text(slot, campaign)
    recent = any(post.get("round") == 4 and post.get("role") == "shop" and post.get("author") == name
                 and post.get("thread") is None and type(post.get("ts")) in (int, float)
                 and 0 <= now - post["ts"] < BROADCAST_GAP for post in posts)
    if focus and not recent:
        return "announcement", operator_text(slot, focus=focus)
    return None


def forum_slice(role, since=0):
    """Read recent posts and page forward across the active reply window when needed."""
    latest = get(f"/api/forum?role={role}&limit=100")
    if not since or not latest or latest[0]["id"] <= since + 1:
        return latest
    posts = {post["id"]: post for post in latest}
    cursor = since
    for _ in range(8):
        page = get(f"/api/forum?role={role}&since={cursor}&limit=100")
        if not page or page[-1]["id"] <= cursor:
            break
        posts.update((post["id"], post) for post in page)
        cursor = page[-1]["id"]
        if cursor >= latest[0]["id"] or len(page) < 100:
            break
    else:
        raise ValueError("forum reply history is incomplete")
    return [posts[key] for key in sorted(posts)]


def audit_discovery():
    now = int(time.time())
    shops = get("/api/shops")["shops"]
    posts = [*forum_slice("buyer"), *forum_slice("shop")]
    talks = get("/api/talks?limit=500")
    ledger = get("/api/ledger?after=-500")
    buyer_posts = [p for p in posts if p["role"] == "buyer"]
    shop_posts = [p for p in posts if p["role"] == "shop"]
    feeds = (buyer_posts, shop_posts, talks, ledger)
    if not all(feeds):
        raise ValueError("public discovery coverage is incomplete")
    start = max(now - 1800, *(min(row["ts"] for row in feed) for feed in feeds))
    counts = discovery_metrics(posts, talks, ledger, shops, start=start, end=now)
    own = next(row for row in shops if row["name"] == SHOP)
    catalog = get("/api/catalog")
    labels = {row["sku"]: row["name"] for row in catalog}
    for row in shops:
        stock = [count for count in (row.get("stock") or {}).values() if type(count) is int and count > 0]
        counts[row["name"]]["stock_skus"] = len(stock)
        counts[row["name"]]["stock_units"] = sum(stock)
    reply = select_forum_reply(buyer_posts, shop_posts, catalog, own["stock"], shop=SHOP, now=now)
    missing = Counter(r["data"].get("sku", r["data"].get("item")) for r in ledger
                      if r.get("round") == 4 and r.get("kind") == "settle" and start <= r["ts"] <= now
                      and isinstance(r.get("data"), dict) and not r["data"].get("sealed"))
    missing = [{"sku": sku, "name": labels[sku], "settled": n} for sku, n in missing.most_common()
               if sku in labels and not own["stock"].get(sku)][:10]
    attributed = {}
    db = RUNTIME / "negotiation" / "state.sqlite3"
    if db.is_file():
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
            boundary = (now - 24 * 3600, now)
            for source, thread, count in conn.execute(
                """SELECT source, CASE WHEN source='forum_offer_public'
                           THEN CAST(substr(ref, 1, instr(ref, ':')-1) AS INTEGER)
                           ELSE json_extract(body, '$.thread') END AS thread, count(*)
                   FROM observation WHERE epoch='4' AND source IN ('forum_offer_public','forum_offer_contact')
                   AND observed_at BETWEEN ? AND ? GROUP BY source, thread""", boundary
            ):
                cohort = attributed.setdefault(thread, {"published": 0, "contacts": 0, "quotes": 0,
                                                        "checkouts": 0, "settled": 0, "net_credits": 0})
                cohort["published" if source == "forum_offer_public" else "contacts"] = count
            for thread, quotes, checkouts, settled, receipts in conn.execute(
                """SELECT json_extract(p.body, '$.forum_thread'), count(p.ref), count(d.operation_id),
                          count(s.receipt_id), coalesce(sum(s.cash_delta), 0)
                   FROM observation p LEFT JOIN operation o ON o.epoch=p.epoch AND o.kind='sale' AND o.request_ref=p.ref
                   LEFT JOIN checkout_delivery d ON d.operation_id=o.id
                   LEFT JOIN settlement s ON s.operation_id=o.id
                   WHERE p.epoch='4' AND p.source='direct_offer' AND p.recorded_at BETWEEN ? AND ?
                          AND json_type(p.body, '$.forum_thread')='integer' GROUP BY 1""", boundary):
                attributed.setdefault(thread, {"published": 0, "contacts": 0}).update(
                    quotes=quotes, checkouts=checkouts, settled=settled, net_credits=receipts)
    print(json.dumps({"from": start, "to": now, "shops": counts, "out_of_stock_market_sales": missing,
                      "eligible_public_reply": asdict(reply) if reply else None,
                      "forum_offer_cohort_last_24h": attributed}, ensure_ascii=True))
    return 0


def restock_prompt(window, sent):
    now, opens, closes = (window.get(key) for key in ("now", "opens_at", "closes_at"))
    if (window.get("round") != 4 or any(type(value) is not int for value in (now, opens, closes))
            or window.get("open") is not True or not opens <= now <= closes - 50 or sent >= opens):
        return None
    return (
        f"운영자 승인 입고 창 {opens}. 지금 공식 도매 창이 열려 있습니다. "
        f"wholesale_ops에 op=fill_assortment, opens_at={opens}를 넣어 수요가 확인된 저재고 보충과 후보 견적을 검증하세요. "
        "도구가 후보 또는 안전한 견적을 확인하지 못하면 이번 창을 건너뛰세요. "
        "지급 불명확, 준비금 부족, 429 시 추가 결제를 만들지 마세요. 실제 고객 결제를 우선하세요. "
        "인증 인벤토리에 입고와 판매 가격이 모두 확인된 상품이 있다면 update_public_card를 실행하고 입고 SKU를 남기세요. "
        "포럼 게시 슬롯은 별도 감시기가 고객 답글과 함께 처리합니다."
    )


def current_restock_round(window):
    if not isinstance(window, dict) or type(window.get("round")) is not int:
        raise ValueError("unrecognized restock response")
    return window["round"] == 4


MAROO_RPC = "https://rpc-testnet.maroo.io"
SUPPLY_TX = re.compile(r"supply-tx:(0x[0-9a-f]{64})$")


def _rpc(method, *params):
    request = Request(MAROO_RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                                                 "params": list(params)}).encode(),
                      headers={"content-type": "application/json", "user-agent": "shop-watch/1.0"})   # 403 without
    with urlopen(request, timeout=15) as response:
        body = json.load(response)
    if body.get("error") or body.get("result") is None:
        raise RuntimeError(f"rpc {method}: {body.get('error')}")
    return body["result"]


def release_unsent_supply(store, operation, now):
    """Release a pending supply transfer whose wallet call failed before broadcast. Proof: the quote expired, and the
    shop wallet has sent nothing since the last confirmed supply transfer before it (its nonce is that one's + 1, and
    nothing is queued). Anything less certain stays pending for a person."""
    quote = store.observation("4", "supply_quote", operation, now)
    error = store.observation("4", "supply_wallet_error", operation, now)
    if not quote or not error:
        return False
    try:
        expires = quote["observed_at"] + quote["body"]["expires_in"]
    except (KeyError, TypeError):
        return False
    if now < expires + 300:
        return False
    with store.connection() as db:                       # closed on exit (a bare sqlite3 "with" leaves it open)
        row = db.execute("""SELECT s.receipt_id FROM settlement s JOIN operation o ON o.id=s.operation_id
                            WHERE o.kind='supply' AND o.scope=? AND s.receipt_id LIKE 'supply-tx:%'
                            ORDER BY s.confirmed_at DESC LIMIT 1""", (SHOP,)).fetchone()
    found = SUPPLY_TX.match(row[0].casefold()) if row else None
    if not found:
        return False
    try:
        last = _rpc("eth_getTransactionByHash", found[1])
        wallet, used = last["from"], int(last["nonce"], 16)
        latest = int(_rpc("eth_getTransactionCount", wallet, "latest"), 16)
        queued = int(_rpc("eth_getTransactionCount", wallet, "pending"), 16)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return False
    if latest != used + 1 or queued != latest:
        return False                       # the wallet sent something since: a person has to look
    released = store.release(operation, remote_terminal=True)
    store.observe("4", "supply_released_unsent", operation, now, now,
                  {"wallet_nonce": latest, "last_supply_tx": found[1]})
    print(f"[restock] released {operation}: wallet nonce {latest} unchanged since {found[1][:12]}…", flush=True)
    return released


def dispatch_restock(window):
    text = restock_prompt(window, 0)
    now, opened = window.get("now"), window.get("opens_at")
    if type(now) is not int or type(opened) is not int:
        return "invalid_window"
    if abs(int(time.time()) - now) > 10:
        return "stale_window"
    store = Store(RUNTIME / "negotiation" / "state.sqlite3")
    if not text and not store.path.is_file():
        return "outside_window"
    if not store.path.is_file() or not store.initialized():
        store.initialize()
    pending = store.pending_supply_operation("4", SHOP)
    if pending and not store.observation("4", "supply_transfer", pending, now):
        # 12/3: a wallet RuntimeError at 03:42 left q-0753… pending with no hash; every restock window stopped for
        # 4h45m although the chain showed nothing was ever sent
        if release_unsent_supply(store, pending, int(time.time())):
            pending = None
            if not text:
                return "released_unsent_supply"
        else:
            return "transfer_hash_unknown"
    if pending:
        if store.observation("4", "supply_confirmation_terminal", pending, now):
            return "awaiting_ledger"
        text = ("운영자 입고 확인 요청입니다. wholesale_ops에 op=reconcile_supply만 전달하세요. "
                "결과의 action과 reason을 알려주세요. 새 요청과 송금은 보류합니다.")
        dispatch_scope = f"dispatch:{SHOP}:{pending}"
    elif not text:
        return "outside_window"
    else:
        if store.work_active("4", "restock", f"{SHOP}:{opened}", now):
            return "tool_started"
        dispatch_scope = f"dispatch:{SHOP}:{opened}"
    if store.work_active("4", "restock", dispatch_scope, now):
        return "awaiting_tool"
    with urlopen(f"{APP}/api/state", timeout=4) as response:
        app = json.load(response)
    if app.get("agent") != SHOP or "wholesale_ops" not in (app.get("forged") or {}):
        raise ValueError("Shop mini-app or registered wholesale_ops unavailable")
    if not pending and int(time.time()) > window["closes_at"] - 50:
        return "outside_window"
    if not store.claim_work("4", "restock", dispatch_scope, now, 35 if pending else 65):
        return "awaiting_tool"
    # The request may reach the kit even if the HTTP response is lost.
    try:
        notify(opened, text=text)
    except (TimeoutError, OSError):
        return "dispatch_unconfirmed"
    return "dispatched"


def check_restock_dispatch(window):
    try:
        outcome = dispatch_restock(window)
    except (OSError, ValueError, KeyError, sqlite3.OperationalError) as error:
        print(f"Assortment dispatch delayed ({type(error).__name__}): {error}", flush=True)
        return
    if outcome not in {"outside_window", "awaiting_tool"}:
        print(json.dumps({"restock_window": window.get("opens_at"), "dispatch": outcome}), flush=True)
    return outcome


def watch_assortment():
    while True:
        try:
            window = get("/api/restock")
            if not current_restock_round(window):
                return 0
            check_restock_dispatch(window)
        except (OSError, ValueError, KeyError) as error:
            print(f"Assortment check delayed ({type(error).__name__})", flush=True)
        time.sleep(5)


def start_market_worker():
    suffix = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    log = RUNTIME.parent / "logs" / f"market-operations-{suffix}.log"
    with log.open("xb") as stream:
        options = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {
            "start_new_session": True,
        }
        child = subprocess.Popen([sys.executable, "-B", __file__, "--watch"],
                                 stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, **options)
    print(json.dumps({"launched": child.pid, "log": log.name}), flush=True)
    return 0


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Dispatch a due promotion to the local Shop agent")
    parser.add_argument("--background", action="store_true", help="Start the market watcher with its own runtime log")
    parser.add_argument("--once", action="store_true", help="Run one promotion check and dispatch a due slot")
    parser.add_argument("--reply-once", action="store_true", help="Dispatch at most one eligible customer reply")
    parser.add_argument("--restock-watch", action="store_true", help="Dispatch one assortment check per verified open window")
    parser.add_argument("--audit-discovery", action="store_true", help="Compare public forum, inbound messages and settlements without posting")
    parser.add_argument("--sale-campaign", metavar="SKU", help="Prioritize the active launch campaign for this SKU")
    args = parser.parse_args()
    if args.background and (not args.watch or args.once or args.reply_once or args.restock_watch or args.audit_discovery or args.sale_campaign):
        parser.error("--background requires --watch on its own")
    if args.audit_discovery:
        try:
            return audit_discovery()
        except (OSError, ValueError, KeyError, StopIteration, sqlite3.OperationalError) as error:
            print(f"Public discovery audit unavailable ({type(error).__name__})", flush=True)
            return 1
    RUNTIME.mkdir(exist_ok=True)
    if args.background:
        return start_market_worker()
    if args.restock_watch:
        return watch_assortment()
    if args.watch:
        try:
            with worker_lock(RUNTIME / "market-operation.lock"):
                return watch_market(args, OPERATING_STATE)
        except OSError as error:
            print(f"Market operations already active or unavailable ({type(error).__name__})", flush=True)
            return 1
    return watch_market(args, STATE)


def watch_market(args, state):
    dispatch = args.watch or args.once or args.reply_once
    last_signal = json.loads(state.read_text(encoding="utf-8"))["last_signal"] if state.is_file() else 0
    catalog, catalog_at = None, 0
    known_buyers = {}
    db = RUNTIME / "negotiation" / "state.sqlite3"
    if dispatch and not state.exists():
        if args.watch:
            checkpoint(last_signal, state)
        else:
            checkpoint(last_signal)
    if args.watch:
        OPERATING_PID.write_text(f"{os.getpid()}\n", encoding="ascii")
        print(json.dumps({"event": "market_operations_started", "pid": os.getpid()}), flush=True)
    while True:
        ready = None
        market = None
        try:
            if dispatch and state.is_file():
                saved = json.loads(state.read_text(encoding="utf-8"))["last_signal"]
                last_signal = max(last_signal, saved)
            market = get("/api/restock")
            if not current_restock_round(market):
                print("Round 4 is no longer active", flush=True)
                return 0
            if args.watch:
                restock = check_restock_dispatch(market)
                now = market.get("now")
                before, after = market.get("opens_at"), market.get("closes_at")
                if all(type(value) is int for value in (now, before, after)) and (
                    not market.get("open") and 0 <= before - now <= 25
                    or market.get("open") and now <= after - 50
                    and restock in (None, "awaiting_tool", "dispatched", "dispatch_unconfirmed")
                ):
                    time.sleep(3)
                    continue
            posts = get("/api/forum?role=shop&limit=100")
            now = int(time.time())
            ready = due_at(posts, now, last_signal)
            if not dispatch:
                print(json.dumps({"now": now, "next_check": ready}), flush=True)
                return 0
            store = Store(db) if db.is_file() else None
            if store:
                record_public_replies(store, posts, SHOP, now)
            if ready is not None and now >= ready:
                with urlopen(f"{APP}/api/state", timeout=5) as response:
                    if json.load(response).get("agent") != SHOP:
                        raise ValueError("the configured mini-app is not this Shop")
                if catalog is None or now - catalog_at >= 900:
                    catalog, catalog_at = get("/api/catalog"), now
                shops, ledger = get("/api/shops"), get("/api/ledger?after=-500")
                new_buyers = forum_slice("buyer", max(known_buyers, default=0))
                now = int(time.time())
                known_buyers.update((post["id"], post) for post in new_buyers if post.get("round") == 4)
                known_buyers = {key: post for key, post in known_buyers.items() if 0 <= now - post["ts"] <= MENTION_AGE}
                buyers = list(known_buyers.values())
                since = min((post["id"] for post in buyers if post.get("round") == 4
                             and 0 <= now - post["ts"] <= MENTION_AGE), default=0)
                if since and posts and posts[0].get("id", 0) > since:
                    posts = forum_slice("shop", since - 1)
                own = next(row for row in shops["shops"] if row["name"] == SHOP)
                priority, focus = demand_focus(catalog, shops, ledger, buyers, posts, now)
                if store and priority:
                    focus_ref = f"{now}:{':'.join(priority)}"
                    store.observe("4", "public_demand_focus", focus_ref, now, now, {"skus": priority})
                campaign = campaign_waiting(posts, args.sale_campaign, now, db)
                publication = choose_publication(catalog, buyers, posts, own, now, store, campaign, focus,
                                                 market_movers(ledger, own, now))
                # Recheck the actual feed after pagination. A reply may have arrived during discovery.
                ready = due_at(posts, now, last_signal)
                if publication and (not args.reply_once or publication[0].startswith("reply:")) and ready is not None and now >= ready and (
                    not store or store.claim_work("4", "forum", SHOP, now, PUBLICATION_RETRY)
                ):
                    kind, message = publication
                    if args.watch:
                        checkpoint(now, state)
                    else:
                        checkpoint(now)
                    last_signal = now
                    slot = now // FORUM_GAP
                    print(json.dumps({"at": now, "event": "operator_nudge", "slot": slot, "kind": kind, "focus": focus}), flush=True)
                    try:
                        notify(slot, text=message)
                    except TimeoutError:
                        print("Shop reply pending", flush=True)
                elif args.reply_once:
                    print("No eligible customer reply in this slot", flush=True)
                ready = None  # Read back actual publication before scheduling another request.
            elif args.reply_once:
                print(json.dumps({"event": "forum_slot_not_ready", "next_check": ready}), flush=True)
        except (OSError, ValueError, KeyError, StopIteration, sqlite3.OperationalError) as error:
            print(f"Promotion check delayed ({type(error).__name__})", flush=True)
            ready = None
            if not args.watch:
                return 1
        if args.once or args.reply_once:
            return 0
        remaining = ready - time.time() if ready is not None else 15
        next_open = market.get("opens_at", 0) - time.time() if isinstance(market, dict) else 15
        time.sleep(min(5 if 0 <= next_open <= 30 else 15, max(2, remaining)))


if __name__ == "__main__":
    raise SystemExit(main())
