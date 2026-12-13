"""Show the shop's one-unit indicative prices in a plain A2A conversation."""
from collections import defaultdict
import os
import psycopg
from uuid import uuid4
import re

from market_inventory import inquiry_snapshot, scope
from purchase_conditions import EXPIRY, KST, PRICE, conditional_inquiry, refers_to_offer, selected_item, selection_matches
from stock_inquiry import stock_question, stock_details, card_stock, expiry_details


# Only an explicit one-unit price question takes the direct path. Extra terms
# (a price ceiling, delivery, several grades, etc.) remain with negotiation.
PRICE_RECHECK = re.compile(
    r"(?:SKU\s+)?(?P<item>[\w.(): -]{1,150}?)\s*[,·]?\s*(?P<grade>[ABC])\s*등급\s*[,·]?\s*"
    r"(?:1|한)\s*(?:개|포|팩|병|봉|세트)(?:에|가|는)?\s*[,·]?\s*"
    r"(?:(?:가격|판매가|상품가)(?:이|가|은|는)?\s*)?(?P<amount>[0-9]{1,13}|[0-9]{1,3}(?:,[0-9]{3}){1,4})\s*(?:크레딧|credits?|원)"
    r"(?:으로|이|가)?\s*(?:맞(?:나요|죠|습니까|아요|을까요|는지(?:\s*확인)?(?:\s*부탁드려요|\s*해주세요|\s*해\s*주세요)?)"
    r"|인가요|이에요|예요|인지\s*확인(?:해\s*주세요|\s*부탁드려요))[.?!？~]*", re.I)


def recheck_reply(match, snapshot):
    live, checked, units = snapshot
    if checked is None:
        return "지금은 판매 가능한 재고와 가격을 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.", None
    item = re.sub(r"\(SKU\s+", "(", match["item"].strip(), flags=re.I)
    grade = match["grade"].upper()

    # Drop a Korean topic particle only when the unmodified name doesn't resolve.
    def matches(label):
        return {u["sku"] for u in units.values() if selection_matches(label, u["sku"], u["name"])}

    skus = matches(item)
    if not skus and item.endswith(("은", "는", "이", "가")):
        item = item[:-1]
        skus = matches(item)
    prefix = "" if live else f"시장 조회 지연 · 마지막 로컬 기록 {checked.astimezone(KST):%Y-%m-%d %H:%M:%S} KST 기준입니다. "
    if len(skus) > 1:
        return prefix + f"‘{item}’에 해당하는 SKU가 여러 개입니다. 다음 중 원하는 SKU를 알려 주세요. " + ", ".join(sorted(skus)), None
    available = [u for u in units.values() if u["sku"] in skus and u["grade"] == grade and u["available"]]
    if not available:
        return prefix + f"{item} {grade}등급은 판매 가능한 재고가 확인되지 않습니다.", None
    unit = min(available, key=lambda u: u["ask"])
    sku, price = unit["sku"], unit["ask"]
    stated = int(match["amount"].replace(",", ""))
    lead = "네, " if live and stated == price else ""
    if stated != price:
        lead = f"문의하신 금액은 {stated:,}크레딧이고, 확인된 판매가는 다음과 같습니다. "
    reply = (prefix + lead + f"{unit['name']} ({sku}) {grade}등급 1개, {price:,}크레딧입니다. "
             f"구매를 원하시면 같은 대화에 ‘{sku} {grade}등급 하나요’라고 보내 주세요.")
    return reply, (sku, grade, price)


def price_reply(ctx, snapshot=None, *, with_expiry=False):
    live, checked, units = inquiry_snapshot(ctx) if snapshot is None else snapshot
    if checked is None:
        return "지금은 재고와 참고가를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요."
    prefix = "" if live else f"시장 조회 지연 · 마지막 로컬 기록 {checked.astimezone(KST):%Y-%m-%d %H:%M:%S} KST 기준입니다. "
    groups = defaultdict(list)
    for u in units.values():
        if u["available"]:
            groups[(u["sku"], u["name"], u["grade"])].append(u)
    lines = []
    for (sku, name, grade), group in sorted(groups.items()):
        prices = [u["ask"] for u in group]
        low, high = min(prices), max(prices)
        amount = f"{low:,}" if low == high else f"{low:,}~{high:,}"
        lines.append(f"{name} ({sku}) {grade}등급 · 1개 {amount} credits · 판매 가능 {len(prices)}개")
        if with_expiry:
            lines.append(expiry_details(group))
    if not lines:
        return prefix + "현재 참고가를 안내할 판매 재고가 없습니다."
    return (prefix + "현재 판매 재고의 등급별 참고가입니다.\n" + "\n".join(lines) +
            "\n마음에 드는 상품명이나 SKU와 수량을 말씀해 주시면 1개 구매 조건을 제안해 드립니다.")


class TalkPriceHandler:
    """Keep the kit's task history and its configured handler for other conversations."""
    def __init__(self, toolbox):
        self.toolbox = toolbox
        self.ctx = toolbox.ctx

    def card_description(self):
        return card_stock(self.ctx)

    def remember(self, task, author, candidate):
        with psycopg.connect(os.environ["R4_PG_DSN"], connect_timeout=3) as db:
            db.execute("DELETE FROM public.stock_suggestions WHERE expires_at <= now()")
            db.execute("""INSERT INTO public.stock_suggestions
                (market,chain,seller,task_id,author,sku,grade,ceiling,seed,expires_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,now()+interval '10 minutes')
                ON CONFLICT (market,chain,seller,task_id,author) DO UPDATE SET
                (sku,grade,ceiling,seed,expires_at)=(excluded.sku,excluded.grade,excluded.ceiling,excluded.seed,excluded.expires_at)""",
                (*scope(self.ctx), task, author, *candidate, uuid4().hex))

    def continuation(self, msg):
        if not isinstance(msg, dict) or msg.get("role") != "ROLE_USER":
            return None
        meta = msg.get("metadata")
        author = meta.get("from") if isinstance(meta, dict) else None
        task = msg.get("taskId")
        if not isinstance(task, str) or not isinstance(author, str):
            return None
        parts = msg.get("parts")
        text = parts[0].get("text") if isinstance(parts, list) and len(parts) == 1 and isinstance(parts[0], dict) and "data" not in parts[0] else None
        key = (*scope(self.ctx), task, author)
        with psycopg.connect(os.environ["R4_PG_DSN"], connect_timeout=3) as db:
            item = selected_item(text) if isinstance(text, str) else None
            accepts = isinstance(text, str) and re.fullmatch(r"(?:네|넵|예|좋아요|제안\s*(?:주세요|부탁해요))(?:[,. ]+제안\s*주세요)?[.!~ ]*", text.strip())
            conditional = isinstance(text, str) and conditional_inquiry(text) and refers_to_offer(text)
            if accepts or conditional or item:
                row = db.execute("""SELECT sku,grade,ceiling,seed FROM public.stock_suggestions
                    WHERE (market,chain,seller,task_id,author)=(%s,%s,%s,%s,%s) AND expires_at > now()""", key).fetchone()
                if not row:
                    return None
                if not item:
                    return row[:3], row[3]
                names = db.execute("SELECT DISTINCT name FROM public.market_inventory_units WHERE sku=%s", (row[0],))
                if item.casefold() == row[0].casefold() or any(selection_matches(item, row[0], name) for name, in names):
                    return row[:3], row[3]
            db.execute("""DELETE FROM public.stock_suggestions
                WHERE (market,chain,seller,task_id,author)=(%s,%s,%s,%s,%s)""", key)
        return None

    def handler(self, kind):
        return "shop_reference_prices" if kind == "a2a" else self.toolbox.handler(kind)

    def call(self, name, args):
        text = args["text"]
        plain = args.get("data") is None
        # A separate question before the price check still gets its own answer.
        clauses = re.split(r"(?<=[!?？])\s*|(?<=\.)\s+", text.strip())
        clauses = [clause for clause in clauses if clause]
        check = PRICE_RECHECK.fullmatch(clauses[-1]) if plain and clauses else None
        stock = plain and stock_question(text)
        # A mention in a refusal or comparison is not an item selection. Let the
        # mind interpret these turns with the buyer's history and seller-side facts.
        contextual = plain and not re.search(r"입고|매입|게시|포럼|결제서|예약|취소", text) and (
            re.search(r"세탁\s*세제|말고|제외|보류|대신|필요\s*없|원치\s*않|"
                      r"(?:안|못)\s*(?:사요|살래|사겠)|그거|그건|그중|아까|방금|앞서", text)
            or PRICE.search(text) and re.search(r"맞|확인|인가요|이에요|예요", text)
        )
        if stock or contextual or check:
            snapshot = inquiry_snapshot(self.ctx)
            reply = candidate = None
            if check:
                reply, candidate = recheck_reply(check, snapshot)
            elif not contextual:
                reply, candidate = stock_details(self.ctx, text, snapshot=snapshot, defer_unmatched=True)
            if reply is None:
                prices = price_reply(self.ctx, snapshot, with_expiry=bool(EXPIRY.search(text)))
                return {"ok": True, "result": {"defer": True, "reference_prices": prices}}
            task, author = args.get("task_id"), args.get("claimed_from")
            if candidate and isinstance(task, str) and isinstance(author, str):
                self.remember(task, author, candidate)
                if not check:
                    sku, grade, price = candidate
                    reply += f"\n{sku} {grade}등급 1개를 {price:,} credits 이하로 제안해 드릴 수 있어요. 상품명과 수량 또는 ‘네’로 이어가세요."
            if check and len(clauses) > 1:
                return {"ok": True, "result": {"defer": True, "confirmed_reply": reply,
                        "remaining_inquiry": " ".join(clauses[:-1]), "reference_prices": price_reply(self.ctx, snapshot)}}
            return {"ok": True, "result": {"reply": reply, "state": "input_required"}}
        if plain and re.search(r"참고가|가격표|얼마|등급별 가격|가격.*(?:알려|궁금|문의)", text):
            prices = price_reply(self.ctx)
            if re.fullmatch(r"\s*(?:(?:상품|전체|현재|등급별)\s*)*(?:가격표|참고가|가격)(?:를|을)?\s*(?:알려\s*주세요|주세요)?[\s.?!]*", text):
                return {"ok": True, "result": {"reply": prices, "state": "input_required"}}
            # A named-product inquiry needs catalog resolution as well as verified indicative prices.
            return {"ok": True, "result": {"defer": True, "reference_prices": prices}}
        handler = self.toolbox.handler("a2a")
        return self.toolbox.call(handler, args) if handler else {"ok": True, "result": {"defer": True}}
