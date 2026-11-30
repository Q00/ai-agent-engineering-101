"""Keep approved forum outreach moving through the existing official Shop agent."""

from argparse import ArgumentParser
from datetime import datetime
import json
import sqlite3
import time
from urllib.request import Request, urlopen

from rank_watch import RUNTIME, get
from shop.campaign import FORUM_GAP, campaign_terms
from shop.presence import KST
from shop.store import Store


SHOP = "seochanit"
APP = "http://127.0.0.1:8800"
STATE = RUNTIME / "promotion-watch-state.json"


def due_at(posts, now, last_signal):
    """Use public Shop timestamps and wait when the recent forum feed is incomplete."""
    if not isinstance(posts, list):
        return None
    times = [post["ts"] for post in posts if isinstance(post, dict) and type(post.get("ts")) in (int, float)
             and 0 <= post["ts"] <= now + 5]
    if len(posts) >= 100 and (len(times) != len(posts) or min(times) > now - FORUM_GAP):
        return None
    own = [post["ts"] for post in posts if isinstance(post, dict) and post.get("author") == SHOP
           and post.get("role") == "shop" and post.get("round") == 4 and type(post.get("ts")) in (int, float)
           and 0 <= post["ts"] <= now + 5]
    return int(max(last_signal, max(own, default=0))) + FORUM_GAP + 3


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


def operator_text(slot, campaign=None):
    if campaign:
        sku, mode = campaign
        return (
            f"승인된 판매 행사 게시 시각 {slot}. 감시기가 현재 게시 가능 간격과 기존 게시 여부를 확인했습니다. "
            f"sell_campaign에 sku={sku}, mode={mode}, activate=true를 넣으세요. "
            "action=ready이면 update_public_card를 갱신하고 반환된 post.text를 그대로 forum_ops에 refs=[]로 한 건 게시하세요. "
            "429이면 서버가 안내한 시각을 기다리세요. 실제 구매 수락·정산을 우선하세요."
        )
    angle = ("상품의 실제 쓰임새와 한 묶음의 기준가", "필요한 상품명과 시각으로 문의하는 방법",
             "재고 확인부터 같은 대화에서 결제까지 이어가는 방법")[slot % 3]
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


def notify(slot, campaign=None):
    request = Request(f"{APP}/api/chat", method="POST",
                      data=json.dumps({"user": "operator", "text": operator_text(slot, campaign)}, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json; charset=utf-8"})
    with urlopen(request, timeout=12) as response:
        return response.status


def checkpoint(now):
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps({"last_signal": now}), encoding="utf-8")
    temp.replace(STATE)


def restock_prompt(window, sent):
    now, opens, closes = (window.get(key) for key in ("now", "opens_at", "closes_at"))
    if (window.get("round") != 4 or any(type(value) is not int for value in (now, opens, closes))
            or window.get("open") is not True or not opens <= now <= closes - 50 or sent >= opens):
        return None
    return (
        f"운영자 승인 입고 창 {opens}. 지금 공식 도매 창이 열려 있습니다. "
        "wholesale_ops의 op=fill_assortment를 한 번 호출해 수요가 확인된 저재고 보충 및 신규 후보 견적을 검증하세요. "
        "도구가 후보 또는 안전한 견적을 확인하지 못하면 이번 창을 건너뛰세요. "
        "지급 불명확, 준비금 부족, 429 시 추가 결제를 만들지 마세요. 실제 고객 결제를 우선하세요. "
        "인증 인벤토리에 입고와 판매 가격이 모두 확인된 상품이 있다면 update_public_card를 실행하세요. "
        "서버의 포럼 게시 간격이 지난 경우에만 '[신규 입고] seochanit' 한 건에 확인된 상품명·등급·현재 가격을 알리세요. "
        "재고 수량을 쓰거나 입고 예정 상품을 판매 중으로 표시하지 마세요. 게시 글 ID와 확인된 입고 SKU를 남기세요."
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Dispatch a due promotion to the local Shop agent")
    parser.add_argument("--sale-campaign", metavar="SKU", help="Prioritize the active launch campaign for this SKU")
    args = parser.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    now = int(time.time())
    last_signal = json.loads(STATE.read_text(encoding="utf-8"))["last_signal"] if STATE.is_file() else now
    if args.watch and not STATE.exists():
        checkpoint(last_signal)
    while True:
        try:
            now = int(time.time())
            market = get("/api/restock")
            if market.get("round") != 4:
                print("Round 4 is no longer active", flush=True)
                return 0
            posts = get("/api/forum?limit=100")
            ready = due_at(posts, now, last_signal)
            if not args.watch:
                print(json.dumps({"now": now, "next_check": ready}), flush=True)
                return 0
            if ready is not None and now >= ready:
                with urlopen(f"{APP}/api/state", timeout=5) as response:
                    if json.load(response).get("agent") != SHOP:
                        raise ValueError("the configured mini-app is not this Shop")
                campaign = campaign_waiting(posts, args.sale_campaign, now, RUNTIME / "negotiation" / "state.sqlite3")
                checkpoint(now)
                last_signal = now
                print(json.dumps({"at": now, "event": "operator_nudge", "slot": now // FORUM_GAP}), flush=True)
                try:
                    notify(now // FORUM_GAP, campaign)
                except TimeoutError:
                    # The official mini-app waits for a reply long after it enqueues the message.
                    print("Shop reply pending", flush=True)
        except (OSError, ValueError, KeyError, sqlite3.OperationalError) as error:
            print(f"Promotion check delayed ({type(error).__name__})", flush=True)
            if not args.watch:
                return 1
        time.sleep(45)


if __name__ == "__main__":
    raise SystemExit(main())
