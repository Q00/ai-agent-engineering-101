"""Demand facts and stock coverage used by look, buy, stats and the meta digest."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

RICE = "G08f8a849"
DAY = 86400
GROUPS = {
    "쌀": r"쌀|백미",
    "취나물": r"취나물",
    "둥굴레차": r"둥굴레\s*차",
    "계란": r"계란|달걀|유정란|특란|대란|등급란|감동란|반숙란",
    "세제": r"세탁\s*세제|표백제|얼룩\s*제거|과탄산|세제",
    "라면": r"라면|신라면|너구리|짜파게티",
}
PATTERNS = {label: re.compile(pattern) for label, pattern in GROUPS.items()}
GENERIC = {"오늘", "신선", "실제", "상품", "인증", "구매", "상품명", "제품명", "국산", "상등급",
           "상태", "조건", "부탁", "가격", "남은", "기한", "소비기한", "등급", "가능", "재고"}


def read(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def recent_rows(path, since):
    """Read the recent tail of append-only logs, skipping concurrently appended fragments."""
    try:
        with path.open("rb") as file:
            file.seek(0, 2)
            position = file.tell()
            carry = b""
            while position:
                start = max(0, position - 65536)
                file.seek(start)
                data = file.read(position - start) + carry
                chunks = data.split(b"\n")
                position = start
                carry = chunks.pop(0) if start else b""
                for line in reversed(chunks):
                    try:
                        row = json.loads(line)
                    except (ValueError, UnicodeError):
                        continue
                    ts = row.get("ts") if isinstance(row, dict) else None
                    if type(ts) not in (float, int):
                        continue
                    if ts < since:
                        return
                    yield row
    except OSError:
        return


def grades_and_units(stock):
    values = stock.get("units", ()) if isinstance(stock, dict) else stock
    return values.values() if isinstance(values, dict) else values


def current_inventory(agent):
    paths = [path for name in ("stock", "book_state")
             if (path := agent / f"data/{name}.json").is_file()]
    return read(max(paths, key=lambda path: path.stat().st_mtime_ns), {}) if paths else {}


def match_name(name, text):
    query = set(re.findall(r"[가-힣]{2,}", text))
    product = set(re.findall(r"[가-힣]{2,}", name)) - GENERIC
    return sum(any(word.startswith(term) for word in query) for term in product)


def demand_class(row, sku):
    count = (row.get("q") or {}).get(sku)
    offered = row.get("skus_offered")
    if type(count) is not int or count < 0 or not isinstance(offered, list):
        return None
    if sku in offered:
        return "offered"
    return "stockout" if count == 0 and not offered else "held" if count > 0 else None


def product_groups(text):
    usable = " ".join(part for part in re.split(r"[,.;!?\n]", text)
                      if not re.search(r"안\s*사|사지\s*않|필요\s*없|제외", part))
    return {label for label, pattern in PATTERNS.items() if pattern.search(usable)}


def comparable(trend, sku):
    return any(isinstance(row, dict) and
               any(type(row.get(key)) in (int, float) and row[key] > 0 for key in ("p25", "median"))
               for row in (trend.get("prices", {}).get(sku) or {}).values())


# Match the actual product requested, including the catalog category where a
# matching word alone could select accessories, snacks, or an unrelated SKU.
STOCKOUT_REPLY = re.compile(r"조건에 맞는 재고가 없|이전 상품은 품절|재고가 없습니다")
STOCKOUT_PRODUCTS = (
    ("세제", r"세탁\s*세제", r"세탁\s*세제|런드리\s*디터전트", r""),
    ("두부", r"두부", r"^(?!.*(?:과자|튀김|간식|찌개용 양념|찌개 양념|곤약|두부면|순두부면|두부조림|즉석국)).*두부", r""),
    ("신선 야채", r"신선\s*(?:야채|채소)", r"쌈채소|모듬채소|모듬야채", r"신선야채"),
    ("시리얼", r"시리얼|그래놀라", r"시리얼|그래놀라", r"가공 시리얼"),
    ("소주", r"소주", r"소주", r"음료|주류"),
    ("일반 치약", r"치약", r"^(?!.*(?:교정|꽂이|거치대)).*치약", r""),
    ("일반 칫솔", r"칫솔", r"^(?!.*(?:교정|꽂이|거치대|살균기|보관함)).*칫솔", r""),
    ("김치", r"김치", r"김치", r">김치$"),
    ("무안 양파 3~5kg", r"무안.{0,20}양파", r"(?=.*무안)(?=.*양파)(?=.*(?<!\d)[345]\s*kg)", r"신선야채"),
    ("새청무쌀 5kg", r"새청무\s*쌀\s*5\s*kg", r"(?=.*새청무)(?=.*쌀)(?=.*(?<!\d)5\s*kg)", r"시리얼/곡물/콩류"),
    ("등산 양말", r"등산\s*양말", r"(?=.*등산)(?=.*양말)", r""),
    ("물병", r"물병", r"^(?!.*(?:세척|가방|커버)).*(?:물병|텀블러|보틀)", r""),
    ("전기주전자", r"전기\s*주전자|전기\s*포트|새 주전자", r"^(?!.*(?:부품|뚜껑|필터|케이스)).*전기\s*(?:주전자|포트)", r""),
    ("가스레인지", r"가스\s*레인지", r"^(?!.*(?:덮개|가림막|받침|후드)).*가스\s*레인지", r""),
    ("소형 전기밥솥", r"(?:작은|소형).{0,15}(?:전기)?밥솥", r"(?=.*밥솥)(?=.*(?<!\d)[1234](?:\s*[-~]\s*[234])?\s*인용)", r""),
    ("에너저틱 UEC-180", r"UEC\s*[-–]?\s*180", r"UEC\s*[-–]?\s*180", r""),
    ("전자레인지", r"전자레인지|전자렌지", r"^(?!.*(?:수프|만두|선반|커버|용기|전용)).*(?:전자레인지|전자렌지)", r""),
    ("된장 3kg 한 통", r"된장\s*3\s*kg", r"(?=.*된장.*(?<!\d)3\s*kg)(?!.*[x×]\s*[2-9]\s*개)", r"소스/양념/조미료"),
    ("배드민턴 라켓", r"배드민턴\s*라켓", r"(?=.*배드민턴)(?=.*라켓)", r""),
    ("조리 생선", r"조리된 생선|생선구이|데워 먹을 수 있는.{0,10}생선", r"구이|스테이크|조리", r"가공/조리 생선"),
    ("보리차", r"보리차", r"^(?!.*(?:커피|진액|베이스|향)).*보리차", r""),
    ("오레오 화이트 100g", r"오레오\s*화이트\s*100\s*g", r"오레오\s*화이트\s*100\s*g", r""),
)
STOCKOUT_RULES = [
    (label, *(re.compile(pattern, re.I) for pattern in (query, name, category)))
    for label, query, name, category in STOCKOUT_PRODUCTS
]


def stockout_catalog_matches(text, catalog):
    matches = {}
    for label, query, name, category in STOCKOUT_RULES:
        hit = query.search(text)
        if hit is None or re.match(r"\s*(?:말고|제외|안\s*사)", text[hit.end():]):
            continue
        matches[label] = tuple(
            sku for sku, row in catalog.items()
            if name.search(row.get("name") or "") and category.search(row.get("category") or "")
        )
    return matches


def choose_stockout_sku(codes, quantities, products, text, priced, supply):
    # Prefer a matching SKU observed by the desk, then a known market item
    # and the closest product name. The caller can still choose any tool.
    return max(codes, key=lambda sku: (
        quantities.get(sku) == 0, sku in priced, match_name(products[sku], text),
        sku in supply, sku), default=None)


def candidates(agent, now):
    catalog = read(agent / "data/catalog.json", [])
    catalog = catalog.values() if isinstance(catalog, dict) else catalog
    catalog = {row["sku"]:row for row in catalog if isinstance(row, dict)
               and row.get("kind") in {"food", "goods"} and row.get("sku")}
    products = {sku:str(row.get("name") or sku) for sku,row in catalog.items()}
    stock = current_inventory(agent)
    held = Counter(row.get("sku") for row in grades_and_units(stock))
    public = read(agent / "data/market_comparisons.json", {})
    fresh = isinstance(public.get("as_of"), (int, float)) and 0 <= now-public["as_of"] <= 900
    trend = public if fresh else read(agent / "data/trend.json", {})
    group_source = defaultdict(list)
    qualified_price = {sku for sku in products if comparable(trend, sku)}
    for sku, name in products.items():
        for label, pattern in PATTERNS.items():
            if pattern.search(name):
                group_source[label].append(sku)
    # Join only the nearby response from the same buyer. The compact demand row
    # can truncate the line that disambiguates the product from generic wording.
    full = defaultdict(list)
    for event in recent_rows(agent / "logs/talk.jsonl", now - 21600):
        if event.get("from") and event.get("text"):
            full[event["from"]].append(event)
    recorded = list(recent_rows(agent / "data/demand.jsonl", now - 21600))
    recorded_at = defaultdict(list)
    for event in recorded:
        recorded_at[event.get("from")].append(event["ts"])
    # Some desk responses have no corresponding structured event.
    for buyer, events in full.items():
        recorded.extend(dict(event, skus_offered=[]) for event in events
                        if STOCKOUT_REPLY.search(str(event.get("reply") or ""))
                        and not any(abs(event["ts"] - ts) <= 2 for ts in recorded_at[buyer]))
    groups = defaultdict(dict)
    catalog_codes = defaultdict(set)
    trial_matcher = None
    lookup_attempted = False
    for row in sorted(recorded, key=lambda row: row["ts"], reverse=True):
        buyer, ts = row.get("from"), row["ts"]
        if not buyer or row.get("skus_offered") != [] or ts > now:
            continue
        original = min((event for event in full.get(buyer, ()) if abs(event["ts"] - ts) <= 2),
                       key=lambda event: abs(event["ts"] - ts), default={})
        text = original.get("text") or row.get("text") or ""
        quantities = row.get("q") or {}
        if not isinstance(quantities, dict):
            continue
        linked = stockout_catalog_matches(text, catalog)
        if linked:
            for label, codes in linked.items():
                if not codes or any(held[sku] or demand_class(row, sku) == "held" for sku in codes):
                    continue
                observed = [sku for sku in codes if quantities.get(sku) == 0]
                # A raw confirmed no-stock response can repair a missing or
                # wrong structured SKU, even when the desk produced no row.
                if not observed and not STOCKOUT_REPLY.search(str(original.get("reply") or row.get("reply") or "")):
                    continue
                chosen = choose_stockout_sku(codes, quantities, products, text, qualified_price,
                                             trend.get("supply_costs") or {})
                catalog_codes[label].update(codes)
                groups[label].setdefault(buyer, (text, ts, [chosen]))
            continue
        for label in product_groups(text):
            possible = group_source[label]
            if any(demand_class(row, sku) == "held" or held[sku] for sku in possible):
                continue
            # Require an observed stockout for this family, or a recently
            # named catalogue product missing from the desk's abbreviated top three.
            if not any(demand_class(row, sku) == "stockout" for sku in possible) and not any(
                    match_name(products[sku], text) for sku in possible):
                continue
            observed = {sku: match_name(products[sku], text) for sku in possible
                        if demand_class(row, sku) == "stockout"}
            strength = max(observed.values(), default=0)
            identified = [sku for sku, score in observed.items() if strength > 0 and score == strength]
            groups[label].setdefault(buyer, (text, ts, identified))
        for sku in quantities:
            if (sku in products and not held[sku] and demand_class(row, sku) == "stockout"
                    and not any(sku in group_source[label] for label in PATTERNS)
                    and match_name(products[sku], text) > 0):
                normalized = re.sub(r"[^0-9a-z가-힣]", "", products[sku].lower())
                request = re.sub(r"[^0-9a-z가-힣]", "", text.lower())
                explicit = len(normalized) >= 5 and normalized in request
                if not explicit and not lookup_attempted:
                    lookup_attempted = True
                    managed_look = agent / "toolsrc/look/logic.py"
                    if managed_look.is_file():
                        from runpy import run_path
                        trial_matcher = run_path(str(managed_look)).get("verified_trial_product")
                matched = not explicit and trial_matcher is not None and trial_matcher(sku, text, products)
                first = groups[sku].get(buyer)
                if first is None or (matched and sku not in first[2]):
                    groups[sku][buyer] = (text, ts, [sku] if explicit or matched else [])
    result = []
    for label, buyers in groups.items():
        nearby = [(text, ts) for text, ts, _ in buyers.values()]
        trial_choices = {}
        for _, ts, observed in buyers.values():
            for sku in observed:
                if sku not in qualified_price and not held[sku]:
                    trial_choices[sku] = max(ts, trial_choices.get(sku, 0))
        codes = catalog_codes.get(label) or group_source.get(label) or [label]
        eligible = [sku for sku in codes if sku in qualified_price and not held[sku]]
        chosen = max(eligible, key=lambda sku: (sum(match_name(products[sku], text) for text, _ in nearby),
                                                sku), default=None)
        score_rows = [{"sku": sku, "name": products[sku],
                       "name_score": max(int(sku in trial_choices), sum(match_name(products[sku], text) for text, _ in nearby)),
                       "comparison_missing": sku not in qualified_price}
                      for sku in codes if not held[sku]]
        score_rows.sort(key=lambda item: (-item["name_score"], item["sku"]))
        result.append({"label": products.get(label, label), "sku": chosen, "candidates": score_rows,
                       "name": products.get(chosen), "n": len(buyers), "last": max(ts for _, ts in nearby),
                       "trial_choices": dict(sorted(trial_choices.items(), key=lambda item: (
                           -sum(match_name(products[item[0]], text) for text, _ in nearby), -item[1], item[0])))})
    return sorted(result, key=lambda row: (-row["n"], -row["last"], row["label"]))


def observed_sales_by_grade(agent, now):
    by_grade = Counter()
    seen = set()
    for row in recent_rows(agent / "data/book.jsonl", now - DAY):
        for sold in row.get("sold") or ():
            unit = sold.get("unit")
            if unit and unit in seen:
                continue
            if unit:
                seen.add(unit)
            by_grade[sold.get("sku"), sold.get("grade")] += 1
    return by_grade


def purchase_projection(agent, now, items):
    """Grade-specific or SKU-wide inventory using the most recent inventory file."""
    files = [path for name in ("data/stock.json", "data/book_state.json") if (path := agent / name).is_file()]
    if not files:
        return {}
    stock = read(max(files, key=lambda path: path.stat().st_mtime_ns), {})
    size = Counter((row.get("sku"), row.get("grade")) for row in grades_and_units(stock))
    totals = Counter()
    for (sku, _), count in size.items():
        totals[sku] += count
    by_grade = observed_sales_by_grade(agent, now)
    sales_per_sku = Counter()
    for (sku, _), count in by_grade.items():
        sales_per_sku[sku] += count

    data = {}
    for row in items:
        sku, grade = row["sku"], row.get("grade")
        held = size[sku, grade] if grade else totals[sku]
        sold = by_grade[sku, grade] if grade else sales_per_sku[sku]
        data[sku] = dict(held=held, grade=grade, held_hours=round(24*held/sold, 1) if sold else None,
                         after_hours=round(24*(held+row["qty"])/sold, 1) if sold else None)
    return data


def native_prices_coverage(agent, now, selected=None):
    stock = read(agent / "data/stock.json", {})
    sizes, items = Counter(), {}
    for row in grades_and_units(stock):
        sku, grade = row.get("sku"), row.get("grade")
        if not sku or grade not in ("A", "B", "C") or selected is not None and sku not in selected:
            continue
        key = sku, grade
        sizes[key] += 1
        items[key] = "쌀 5kg" if sku == RICE else str(row.get("name") or sku)
    by_grade = observed_sales_by_grade(agent, now)
    results = []
    for (sku, grade), count in sizes.most_common():
        sales = by_grade[sku, grade]
        hours = f"약 {count * 24 / sales:.0f}시간분" if sales else "소진 시간 미확인"
        results.append(f"{items[sku, grade]}({sku}) {grade} {count}개 · 최근 24h 판매 {sales}개 · {hours}")
    return results


def trading_outcome(root, now):
    state = read(root / "meta/wd.json", {})
    end = min(now, state.get("market_checked_at", 0))
    duration = 21600
    start = end - duration
    if not end or now - end > 1800 or not 0 < (state.get("market_since") or float("inf")) <= start:
        return {"line": "6h 거래 수치 갱신 대기", "as_of": end or None}
    settlements = [row[1] for row in state.get("settles", []) if start < row[0] <= end]
    supplies = [row[1] for row in state.get("supplies", []) if start < row[0] <= end]
    revenue = sum(value for value in settlements if type(value) in (int, float))
    unpriced = sum(type(value) not in (int, float) for value in settlements)
    spend = sum(value for value in supplies if type(value) in (int, float))
    book = list(recent_rows(root / "agent/data/book.jsonl", start - duration - 1800))

    def baseline(at):
        return next((row for row in book if at - 1800 <= row["ts"] <= at
                     and type(row.get("balance")) in (int, float) and type(row.get("units")) is int), None)

    latest, previous, older = (baseline(at) for at in (end, start, start - duration))
    cash = latest["balance"] - previous["balance"] if latest and previous else None
    prior_sales = sum(len(row.get("sold") or ()) for row in book if start - duration < row["ts"] <= start)
    previous_cover = (previous["units"] / prior_sales * 6 if previous and prior_sales else None)
    current_cover = latest["units"] / len(settlements) * 6 if latest and settlements else None
    growing = bool(older and latest and previous and (
        current_cover > previous_cover if current_cover is not None and previous_cover is not None
        else latest["units"] > previous["units"] and len(settlements) <= prior_sales))
    flag = not unpriced and spend > 0 and spend >= 2 * revenue and growing
    cash_label = f"{cash:+,}" if cash is not None else "미확인"
    line = f"6h 판매 {len(settlements)}건·매출 {revenue:,}·매입 {spend:,}·현금 {cash_label}"
    if unpriced:
        line += f" · 금액 미확인 {unpriced}건"
    return {"as_of": end, "line": line, "sales": len(settlements), "revenue": revenue,
            "unpriced_sales": unpriced, "buy_spend": spend, "cash_change": cash,
            "stock_start": previous["units"] if previous else None, "stock_end": latest["units"] if latest else None,
            "stock_cover_hours_previous": previous_cover, "stock_cover_hours": current_cover,
            "spend_and_cover_alarm": flag}


def record_buy_evidence(agent, now, items):
    path = agent / "data/standing_buy/evidence.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as file:
        file.write(json.dumps({"ts": now, "items": items}, ensure_ascii=False) + "\n")

def trial_journal(agent, now):
    return list(recent_rows(agent / "data/standing_buy/trial_buys.jsonl", now - 14 * DAY))


def trial_sold(trial, sold):
    if trial.get("unit"):
        return any(unit.get("unit") == trial["unit"] for unit in sold)
    return any(unit.get("sku") == trial["sku"] and unit.get("grade") == trial.get("grade")
               and abs((unit.get("supplied_at") or 0) - trial["ts"]) <= 180 for unit in sold)


def eligible_trials(agent, now, requested=None):
    candidates_now = candidates(agent, now) if requested is None else requested
    wanted = {}
    for row in candidates_now:
        verified = {item["sku"] for item in row.get("candidates", ())
                    if item.get("comparison_missing") and item.get("name_score", 0) > 0}
        for sku, when in row.get("trial_choices", {}).items():
            if sku in verified:
                wanted[sku] = max(when, wanted.get(sku, 0))
    stock = current_inventory(agent)
    for unit in grades_and_units(stock):
        wanted.pop(unit.get("sku"), None)
    if not wanted:
        return set()
    previous = {}
    for trial in trial_journal(agent, now):
        previous.setdefault(trial["sku"], trial)
    active = {sku: previous[sku] for sku in wanted if sku in previous and wanted[sku] <= previous[sku]["ts"]}
    if not active:
        return set(wanted)
    prior = min(trial["ts"] for trial in active.values()) - 180
    sold = [unit for row in recent_rows(agent / "data/book.jsonl", prior) for unit in (row.get("sold") or [])]
    return {sku for sku in wanted if sku not in active or trial_sold(active[sku], sold)}


def record_trials(agent, entries, now):
    stock = read(agent / "data/stock.json", {})
    items = defaultdict(list)
    for unit in grades_and_units(stock):
        if unit.get("unit"):
            items[unit["sku"]].append(unit)
    path = agent / "data/standing_buy/trial_buys.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as file:
        for entry in entries:
            matches = items.get(entry["sku"], [])
            unit = entry.get("unit")
            if len(matches) == 1:
                unit = matches[0]["unit"]
            record = {"ts": now, "sku": entry["sku"], "grade": entry["grade"],
                      "unit": unit, "floor": entry["floor"]}
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def trial_summary(agent, now):
    trials = list(recent_rows(agent / "data/standing_buy/trial_buys.jsonl", now - DAY))
    if not trials:
        return 0, 0
    sold = [unit for row in recent_rows(agent / "data/book.jsonl", now - DAY - 180)
            for unit in (row.get("sold") or [])]
    return len({trial["sku"] for trial in trials}), sum(trial_sold(trial, sold) for trial in trials)
