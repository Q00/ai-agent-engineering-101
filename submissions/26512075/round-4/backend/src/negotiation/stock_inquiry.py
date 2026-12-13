"""Answer public stock counts from verified market units and current local allocations."""
from collections import Counter, defaultdict
from datetime import datetime
import psycopg
import re

from market_inventory import inquiry_snapshot, read_snapshot, recent_settlements
from purchase_conditions import EXPIRY, GRADE, KST, matching_skus


def stock_question(text):
    # Preserve purchase, forum and supply intents for their own handlers.
    if re.search(r"입고|매입|포럼|게시|결제|구매|흥정|예약|취소|홍보", text):
        return False
    return bool(EXPIRY.search(text) or re.search(r"재고|몇\s*(?:개|포|팩|병|봉|세트)|수량|얼마나\s*남|남아\s*있|(?:있나요|있어요|있습니까|남았나요)", text))


def general_question(text):
    # Omitted product means all stock. Do not answer a missing named SKU with unrelated stock.
    stripped = GRADE.sub("", text)
    return not re.sub(r"전체|현재|지금|상점|우리|판매|가능한?|상품|제품|목록|보유|어떤|어떻게|되나요|"
                      r"재고|현황|수량|얼마나|몇|개|포|팩|병|봉|세트|남았|남아|있|보여|알려|확인|"
                      r"하나요|합니까|습니까|나요|어요|아요|죠|줄래요|해주세요|주세요|해요|해|좀|가|이|를|을|는|은|요|[\s?？!.,]", "", stripped)


STOCK_GROUPS = {
    "세탁용품": (r"세탁(?=용품|[·/]|\s*및)", r"세탁망|세탁세제|표백제|과탄산소다|섬유유연제|세탁용품"),
    "청소용품": (r"청소(?:용품|\s*제품)", r"청소|표백제|걸레|수세미|세정제"),
    "생활용품": (r"생활용품", r"생활용품|생활잡화|세탁망|표백제|청소|수세미"),
    "치약": (r"치약", r"치약(?!.*(?:거치대|꽂이))"),
    "칫솔": (r"칫솔(?!\s*(?:꽂이|거치대))", r"칫솔(?!.*(?:꽂이|거치대))"),
}


def card_stock(ctx):
    try:
        checked, units = read_snapshot(ctx)
    except (psycopg.Error, OSError, KeyError, ValueError):
        checked, units = None, {}
    if checked is None or (datetime.now(KST) - checked).total_seconds() > 120:
        return "상품명이나 SKU를 알려 주시면 현재 판매 가능한 재고와 가격을 확인합니다."
    groups = defaultdict(list)
    for unit in units.values():
        if unit["available"]:
            groups[(unit["sku"], unit["name"], unit["grade"])].append(unit["ask"])
    rows = [f"{name} ({sku}) {grade}등급 {len(prices)}개 · 1개 {min(prices):,} credits부터"
            for (sku, name, grade), prices in sorted(groups.items())]
    return f"{checked.astimezone(KST):%m/%d %H:%M KST} 확인 · " + (" / ".join(rows) or "판매 가능 재고 0개") + ". 상품명이나 SKU로 문의해 주세요."


def stock_reply(ctx, text):
    return stock_details(ctx, text)[0]


def expiry_details(units):
    groups = Counter((u["grade"], u["ask"], u["expires_at"]) for u in units)
    rows = []
    now = datetime.now(KST)
    for grade, price, end in sorted(groups, key=lambda key: (key[2] is None, key[2] or 0, key[:2])):
        count = groups[grade, price, end]
        when = "시장에 기한이 등록되지 않음"
        if end is not None:
            expiry = datetime.fromtimestamp(end, KST)
            minutes = max(0, int((expiry - now).total_seconds() // 60))
            days, hours = divmod(minutes // 60, 24)
            when = f"시장 만료 {expiry:%Y-%m-%d %H:%M} KST (남은 기한 {days}일 {hours}시간 {minutes % 60}분)"
        rows.append(f"{grade}등급 {count}개 · 개당 {price:,} credits · {when}")
    return "\n".join(rows)


def stock_details(ctx, text, *, snapshot=None, defer_unmatched=False):
    live, checked, units = inquiry_snapshot(ctx) if snapshot is None else snapshot
    if checked is None:
        return "현재 판매 가능 수량을 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.", None
    source = "시장 확인" if live else "시장 조회 지연 · 마지막 로컬 기록"
    prefix = f"{source} {checked.astimezone(KST):%Y-%m-%d %H:%M:%S} KST 기준입니다. "
    all_stock = general_question(text)
    # Match sizes and explicit SKUs within the clause that mentions them.
    sentences = re.split(r"[!?？]|(?<!\d)\.|\.(?!\d)", text)
    products = {}
    grades_by_sku = defaultdict(set)
    candidates = set()
    missing = set()
    for sentence in sentences:
        secondary = bool(re.search(r"도\s*(?:있으면|있다면|있나요|함께|같이)|그\s*밖|그\s*외|추가로", sentence))
        for clause in re.split(r"[,;]|(?:와|과|하고|이랑|그리고)\s+", sentence):
            clause = clause.strip()
            if not clause:
                continue
            names = matching_skus(clause, units)
            for label, (query, pattern) in STOCK_GROUPS.items():
                if not re.search(query, clause):
                    continue
                members = {u["sku"]: u["name"] for u in units.values()
                           if re.search(pattern, u["name"] + " " + (u.get("category") or ""))}
                if not any(u["available"] and u["sku"] in members for u in units.values()):
                    missing.add(label)
                # A named SKU or product narrows the match; a category request expands it.
                if not names or secondary:
                    products.update(members)
                    for sku in members:
                        grades_by_sku[sku].update(g.upper() for g in GRADE.findall(clause))
                    if not secondary:
                        candidates.update(members)
            for sku in names:
                grades_by_sku[sku].update(g.upper() for g in GRADE.findall(clause))
            if not secondary:
                candidates.update(names)
            products.update(names)
    if all_stock:
        products = {u["sku"]: u["name"] for u in units.values()}
    if not products and not missing:
        if units and defer_unmatched:
            return None, None
        return prefix + ("보유 재고가 0개입니다." if not units else "요청과 일치하는 상품을 찾지 못했습니다. 상품명 또는 SKU를 알려 주세요."), None
    lines = []
    candidate = None
    example = None
    for sku, name in sorted(products.items()):
        grades = grades_by_sku[sku] or ({g.upper() for g in GRADE.findall(text)} if len(products) == 1 or all_stock else set())
        available = [u for u in units.values() if u["sku"] == sku and u["available"]
                     and (not grades or u["grade"] in grades)]
        counts = Counter(u["grade"] for u in available)
        detail = ", ".join(f"{g}등급 {n}개" for g,n in sorted(counts.items()))
        label = "·".join(sorted(grades)) + "등급 " if grades else ""
        line = f"{name} ({sku}) · {label}판매 가능 {len(available)}개"
        if detail and not grades:
            line += f" ({detail})"
        if available:
            if example is None:
                example = sku
            low, high = min(u["ask"] for u in available), max(u["ask"] for u in available)
            amount = f"{low:,}" if low == high else f"{low:,}~{high:,}"
            line += f" · 1개 {amount} credits"
            if len(counts) > 1:
                for grade in sorted(counts):
                    prices = [u["ask"] for u in available if u["grade"] == grade]
                    band = f"{min(prices):,}" if min(prices) == max(prices) else f"{min(prices):,}~{max(prices):,}"
                    line += f" · {grade}등급 {band} credits"
        if available and EXPIRY.search(text):
            line += "\n" + expiry_details(available)
        if "수확" in text and "쌀" in name:
            year = re.search(r"(?<!\d)((?:20)?\d{2})년산", name)
            line += (f" · 시장 상품명 표기 {year[1]}년산" if year else " · 수확 연도 미등록")
        lines.append(line)
        if available and candidates == {sku} and not all_stock and len(grades) <= 1:
            cheapest = min(available, key=lambda unit: (unit["ask"], unit["grade"]))
            candidate = (sku, cheapest["grade"], cheapest["ask"])
    if missing:
        lines.append("현재 판매 가능 재고 없음: " + ", ".join(sorted(missing)))
    if re.search(r"보증|상태|미개봉|무결점", text):
        lines.append("제품 상태는 시장에 표시된 등급까지 확인됩니다. 개별 하자·미개봉 여부와 보증 조건은 확인할 정보가 없습니다.")
    if example and not candidate:
        lines.append(f"원하는 상품명이나 SKU와 수량을 말씀해 주세요. 예를 들어 ‘{example} 하나요’라고 하시면 1개 구매 조건을 확인해 드립니다.")
    return prefix + "\n" + "\n".join(lines), candidate


# A whole-message match keeps product-specific, forum and purchase requests in their own flows.
STATUS_QUESTION = re.compile(
    r"(?:(?:안뇽|안녕(?:하세요)?|반가워요)[,.!~ ]*)?(?:(?:지금|최근|현재|우리|상점|쪽)\s*)*"
    r"(?:거래|판매|정산)(?:\s*(?:현황|내역|기록|건수|상황))?\s*(?:은|는|이|가)?\s*"
    r"(?:있(?:나[요용염]|어[요용]|습니까)|어때요|어떻게\s*(?:돼요|되나요)|보여\s*주세요|알려\s*주세요)?[?？.!~ ]*"
)


def trade_status_reply(ctx, text):
    if not STATUS_QUESTION.fullmatch(text):
        return None
    rows = recent_settlements(ctx)
    if rows is None:
        sales = "확인된 시장 정산 건수를 지금 조회할 수 없습니다."
    elif rows:
        latest = ", ".join(f"{sku} {amount:,} credits" for _, sku, amount in rows)
        sales = f"누적 확인된 시장 정산은 {rows[0][0]}건입니다. 최근 정산 순서로 {latest}입니다."
    else:
        sales = "누적 확인된 시장 정산은 0건입니다."
    return sales + "\n" + stock_reply(ctx, "전체 재고")
