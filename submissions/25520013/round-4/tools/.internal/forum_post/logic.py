def _public_result(tool, data):
    """Summarize the native result while keeping failures and options visible."""
    data = data if isinstance(data, dict) else {}
    status = data.get("status")
    failure = data.get("error")
    if isinstance(status, int) and status >= 400:
        failure = f"HTTP {status}"
    refused = data.get("refused")
    if refused:
        failure = failure or refused
    facts = []
    options = "look, sleep"
    if tool == "restock":
        logs = data.get("log", [])
        paid = sum(row.get("paid", 0) for row in logs)
        bought = sum(row.get("bought", 0) for row in logs
                     if isinstance(row.get("code"), int) and 200 <= row["code"] < 300)
        problems = [str(row.get("skip") or row.get("code") or "market confirmation missing")
                    for row in logs if row.get("skip") or (row.get("paid") and
                        (not isinstance(row.get("code"), int) or not 200 <= row["code"] < 300))]
        if data.get("open") is False:
            failure = "공급 창 닫힘"
        elif problems:
            failure = " / ".join(dict.fromkeys(problems[:3]))
        facts.append(f"매입 확정 {bought}개, 결제 {paid:,}크레딧")
        if data.get("opens_at"):
            facts.append(f"다음 개장 {data['opens_at']} (Unix 초)")
        options = "inventory_sync, look, sleep" if bought else options
    elif tool == "plan":
        facts.append(f"공급 {'열림' if data.get('supply_open') else '닫힘/미확인'}, 개장 {data.get('opens_at')} (Unix 초)")
        facts.append("확인 항목 " + ", ".join(data.get("due") or []))
    elif tool == "memo":
        facts.append(f"판단 기록 {data.get('id') or '변화 없음'}, sleep {data.get('sleep', '?')}초 후보")
    elif tool in ("book_check", "score", "inventory_sync"):
        if data.get("cash") is not None:
            facts.append(f"현금 {data['cash']:,}크레딧")
        if data.get("balance") is not None:
            facts.append(f"잔고 {data['balance']:,}크레딧")
        if data.get("rank") is not None:
            facts.append(f"순위 {data['rank']}위")
        if data.get("units") is not None:
            facts.append(f"재고 {data['units']}개")
        if "bought_units" in data:
            facts.append(f"매입 {data['bought_units']}개, 판매 {data['sold_units']}개, 만료 {data['expired_units']}개")
    elif tool == "price_rule":
        facts.append(f"가격표 갱신 {data.get('units', len(data))}개")
    elif tool in ("forum_post", "forum_watch"):
        if data.get("post"):
            facts.append(f"게시 1건, ID {data['post']}")
        if data.get("skipped"):
            failure = failure or data["skipped"]
        if data.get("new"):
            for item in data["new"][:2]:
                if isinstance(item, dict):
                    facts.append(f"새 글 {item.get('id')}번 {str(item.get('text', ''))[:120]}")
        if data.get("errors"):
            failure = failure or data["errors"]
    elif tool == "card_writer":
        facts.append(f"카드 {'1건 갱신' if data.get('card') else '변화 없음'}")
    elif tool in ("market_trend", "customer_book", "demand_map", "regular_model", "policy"):
        for key, title in (("sku_count", "시세 품목"), ("buyers", "손님"), ("asks", "문의 품목"),
                           ("view", "정책 행"), ("changes", "변경")):
            value = data.get(key)
            if isinstance(value, (list, dict)):
                value = len(value)
            if isinstance(value, int):
                facts.append(f"{title} {value}건")
    if not facts:
        facts.append("확인된 변화 0건")
    detail = {
        "book_check": "data/book.jsonl", "card_writer": "card.json",
        "customer_book": "data/customer_book.json", "demand_map": "data/asks.json",
        "forum_post": "data/forum.json", "forum_watch": "data/forum_mentions.json",
        "inventory_sync": "data/stock.json", "market_trend": "data/trend.json",
        "memo": "data/lessons.json", "plan": "data/plan.json", "policy": "data/policy_view.json",
        "price_rule": "data/prices.json", "regular_model": "data/regular_demand.json",
        "restock": "data/restock.json", "score": "data/score.json",
    }[tool]
    first = f"FAIL: {' '.join(str(failure).split())[:180]}" if failure else "OK"
    return f"{first}\n{' / '.join(facts)[:490]}\n상세 {detail}\n선택: {options}"


def run(args, kit):
    data = _native_run(args, kit)
    return _public_result('forum_post', data)


run.native = lambda args, kit: _native_run(args, kit)

import hashlib
import json
import re
import time

import httpx


PRICE_MAX_AGE_S = 3600
SAME_BODY_S = 3600
SALES_WINDOW_S = 21600


def rd(path, default):
    try:
        with open(path) as file:
            return json.load(file)
    except (OSError, ValueError):
        return default


def fingerprint(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def history(url, cutoff, cache=None):
    deadline = time.monotonic() + 12
    with httpx.Client(timeout=2.5) as client:
        def fetch(since):
            response = client.get(url, params={"since": since, "limit": 100})
            response.raise_for_status()
            rows = response.json()
            if not isinstance(rows, list):
                raise ValueError("forum history response is not a list")
            return rows

        latest = fetch(0)
        if len(latest) < 100 or latest[0]["ts"] <= cutoff:
            return latest + ((cache or {}).get("posts") or [])
        cache = cache or {}
        floor = cache.get("from")
        cursor = cache.get("cursor")
        if type(floor) in (int, float) and floor <= cutoff and type(cursor) is int and cursor > 0:
            posts = list(cache.get("posts") or [])
            start = cursor
            if latest[0]["id"] <= start + 1:
                return posts + latest
        else:
            start = latest[0]["id"]
            while time.monotonic() < deadline:
                start = max(1, start - 1000)
                posts = fetch(start)
                if start == 1 or (posts and posts[0]["ts"] <= cutoff):
                    break
            else:
                raise ValueError("forum history start unavailable")
            start = posts[-1]["id"] if posts else start
        while start < latest[0]["id"] - 1 and time.monotonic() < deadline:
            batch = fetch(start)
            if not batch or batch[-1]["id"] <= start:
                break
            posts.extend(batch)
            start = batch[-1]["id"]
        if start < latest[0]["id"] - 1:
            raise ValueError("forum history incomplete")
        return posts + latest


BODY_FACT = re.compile(
    r"\bG[0-9a-fA-F]{8}\b|[ABC]\s*등급|상등급|\d[\d,]*\s*(?:크레딧|원|개|시간|%)"
    r"|재고|입고|품절|특가|할인|보증|유통기한|소비기한|판매합니다|있습니다|구매 가능|남아 있|준비했|준비돼|갖췄|\bstock\b|\bprice\b|\bavailable\b", re.I)
DENIED = re.compile(r"악성|사기|거짓말|비방|서버 공격|두 번 결제|승인 없이 송금", re.I)
REVIEW_TERMS = re.compile(r"리뷰|후기|별점|좋아요|\breviews?\b|\bratings?\b|\blikes?\b|\bthumbs up\b", re.I)
REQUEST_TERMS = re.compile(r"부탁|주세요|주시[면기]|(?:눌러|남겨|작성해|달아|써)(?:\s*줘|\s*$)"
                           r"|\bplease\b|\bleave\b|\bwrite\b|\bgive\b|\bclick\b|\btap\b", re.I)


def asks_for_engagement(text):
    return any(REQUEST_TERMS.search(clause[max(0, match.start()-32):match.end()+32])
               for clause in re.split(r"[.!?\n]", text) for match in REVIEW_TERMS.finditer(clause))


MARKET_CLAIM = re.compile(r"공개 시세 중앙값 ([1-9][0-9,]*)크레딧")
SHOP_TERMS = re.compile(r"24시간 보증 · 단골 할인 최대 (\d+(?:\.\d+)?)% \(하한 적용\)")


PRODUCT = re.compile(r"(.+?) \(([A-Za-z0-9_-]+)\) · 인증 ([ABC])등급 · ([1-9][0-9,]*)크레딧")


def verify_model_text(text, kit, fixture, now):
    if DENIED.search(text) or asks_for_engagement(text):
        return '게시 금지 표현'
    stock = fixture.get('stock', rd('data/stock.json', {}))
    units = stock.get('units', []) if isinstance(stock, dict) else stock
    names = {str(unit.get('name') or '').replace('상등급', '').strip() for unit in units}
    claims = []
    market_claim = None
    terms_claim = None
    for line in text.splitlines():
        line = line.strip()
        item = PRODUCT.fullmatch(line)
        if item:
            name, sku, grade, credits = item.groups()
            claims.append((name, sku, grade, int(credits.replace(',', ''))))
        elif reference := MARKET_CLAIM.fullmatch(line):
            if market_claim is not None:
                return "같은 비교 시세는 한 줄로 적는다"
            market_claim = int(reference[1].replace(",", ""))
        elif terms := SHOP_TERMS.fullmatch(line):
            if terms_claim is not None:
                return "보증과 할인은 한 줄로 적는다"
            terms_claim = float(terms[1])
        elif BODY_FACT.search(line) or any(name and name in line for name in names):
            return '품목 주장은 품목명 (SKU) · 인증 B등급 · 12,000크레딧 형식으로 적는다'
    if (market_claim is not None or terms_claim is not None) and len(claims) != 1:
        return "시세·보증·할인은 확인한 한 상품의 가격 줄과 함께 적는다"
    if not claims:
        return None
    if market_claim is not None:
        _, sku, grade, _ = claims[0]
        market = fixture.get("market_comparisons", rd("data/market_comparisons.json", {}))
        median = market.get("prices", {}).get(sku, {}).get(grade, {}).get("median")
        if not isinstance(median, (int, float)) or round(median) != market_claim:
            return f"{sku} {grade} 공개 중앙값 {round(median) if isinstance(median,(int,float)) else '미확인'}"
    if terms_claim is not None:
        settings = fixture.get("desk_policy", rd("data/standing_buy/desk_policy.json", {}))
        policy = fixture.get("policy", rd("data/policy.json", {}))
        discount = settings.get("regular_discount", policy.get("regular_discount", .03))
        if type(discount) not in (int, float) or not 0<=discount<=.10:
            discount = .03
        if abs(terms_claim-discount*100)>1e-9:
            return f"현재 단골 할인 최대 {discount*100:g}%"
    prices = fixture.get('prices', rd('data/prices.json', {}))
    reserved = fixture.get('reserved', rd('data/reserved.json', {}))
    try:
        if 'inventory' in fixture:
            inventory = fixture['inventory']
        else:
            response = httpx.get(kit.market + '/api/inventory',
                                 headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=8)
            response.raise_for_status()
            inventory = response.json()
        local = {unit['unit']: unit for unit in units}
        facts = set()
        for unit in inventory.get('units', []):
            uid = unit['unit']
            expiry = unit.get('expires_at')
            credits = prices.get(uid, {}).get('price')
            if uid not in local or expiry is not None and expiry <= now or reserved.get(uid, {}).get('until', 0) > now:
                continue
            if type(credits) is int and credits > 0:
                name = str(unit.get('name') or local[uid].get('name') or '').replace('상등급', '').strip()
                facts.add((name, unit.get('sku') or local[uid]['sku'], unit.get('grade'), credits))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return '실재고 확인 실패'
    return None if all(claim in facts for claim in claims) else '실재고·인증 등급·결제 가격과 일치하지 않는다'


def _native_run(args, kit):
    dry = args.get('dry')
    fixture = (args.get('fixture') or {}) if dry else {}
    now = fixture.get('now', time.time())
    if kit.name != 'lee-sungsoo':
        return {'skipped': '가게 계정 불일치'}
    state = fixture.get('state', rd('data/forum.json', {}))
    done = state.get('notices_done', [])
    notice_id = args.get('notice_id')
    notices = fixture.get('notices', rd('data/forum_notices.json', [])) if notice_id else []
    notice = next((row for row in notices if row.get('id') == notice_id and notice_id not in done), None)
    text = notice.get('text') if notice is not None else args.get('text')
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 600:
        return {'skipped': '게시할 text가 필요하다'}
    text = text.strip()
    if DENIED.search(text) or asks_for_engagement(text):
        return {'skipped': '게시 금지 표현'}
    if notice is None and (problem := verify_model_text(text, kit, fixture, now)):
        return {'skipped': problem}
    url = kit.market + '/api/forum'
    cutoff = now - SAME_BODY_S
    previous = {key:stamp for key,stamp in state.get("recent_bodies", {}).items()
                if type(stamp) in (int,float) and cutoff < stamp <= now}
    seen = set(previous)
    try:
        rows = fixture['history'] if 'history' in fixture else history(
            url, cutoff, rd('../meta/agent/cache/forum.json', {}))
        verified_posts = [row for row in rows if row.get('role') == 'shop'
                          and (row.get('owner') or row.get('author') or '').casefold() == kit.name.casefold()
                          and isinstance(row.get('text'), str)]
        seen.update(fingerprint(row['text']) for row in verified_posts
                    if type(row.get('ts')) in (int,float) and cutoff < row["ts"] <= now)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {'skipped': '포럼 이력 확인 실패'}
    key = fingerprint(text)
    confirmed = next((row for row in reversed(verified_posts) if notice and notice.get("thread") is not None
                      and row.get("thread") == notice["thread"] and row["text"] == text), None)
    if confirmed:
        if not dry:
            state["notices_done"] = list(dict.fromkeys([*done,notice["id"]]))
            state["last_reply"] = confirmed["ts"]
            with open("data/forum.json", "w", encoding="utf-8") as stream:
                json.dump(state, stream, ensure_ascii=False)
        return {"status":200,"post":confirmed["id"]}
    if key in seen:
        return {"skipped":"같은 본문이 최근 1시간에 게시됐습니다"}
    payload = {'text': text}
    if notice and notice.get('thread') is not None:
        payload['thread'] = notice['thread']
    if dry:
        return {'planned': payload}
    response = httpx.post(url, json=payload, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=8)
    try:
        post = response.json().get('post')
    except (ValueError, AttributeError):
        post = None
    state.update(last=now, post=post, status=response.status_code, notices_done=done, recent_bodies=previous)
    if response.status_code == 200 and post is not None:
        state.setdefault('recent_bodies', {})[key] = now
        state['last_success'] = now
        if notice:
            state['notices_done'] = done + [notice['id']]
            state['last_reply'] = now
        else:
            state['last_stock_post'] = now
    with open('data/forum.json', 'w') as file:
        json.dump(state, file, ensure_ascii=False)
    return {'status': response.status_code, 'post': post}
