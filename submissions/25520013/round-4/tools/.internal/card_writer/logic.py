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
    return _public_result('card_writer', data)


run.native = lambda args, kit: _native_run(args, kit)

import os
import fcntl
import json
import re

import httpx
import time

CORE = {'G08f8a849', 'G3c4127d8', 'Gab7c8b3d'}
ORDER = 'Gab7c8b3d G0746760c G08f8a849 G159be1f8 G02f9f99c G6e208aec G5e1cf31d G3c4127d8 G0467ce40 G2b27288a G00b8acf0 Ge7c7a1f6'.split()
INTRO = (
    '[lee-sungsoo] 동네 쌀·반찬 가게입니다. 등급과 남은 기한은 결제서에 있는 그대로 적고, '
    '값은 시장에서 싼 편으로 맞춥니다. 산 물건이 24시간 안에 고장 나면 시장 수수료까지 돌려드려요. '
    '다시 오신 분은 3% 할인.'
)
CHECKOUT = '말씀만 하시면 바로 결제서를 드립니다(결제는 buy에 가게 이름 lee-sungsoo).'
SKILL = {
    'id': 'buy', 'name': '말씀만 하세요',
    'description': '필요한 물건을 말씀하시면 등급, 남은 기한, 가격과 바로 살 수 있는 결제서를 함께 드립니다.',
    'tags': ['생필품', '식품', '장보기'],
    'examples': ['쌀 5kg 있어요?', '난각번호 1번 계란 있어요?', '쌀 2kg B등급 있어요?'],
}

def rd(path, default):
    try:
        with open(path) as file:
            return json.load(file)
    except (OSError, ValueError):
        return default


def read_thresholds(fixture):
    if 'thresholds' in fixture:
        return fixture['thresholds']
    lock = os.open('data', os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_SH)
        with open('data/policy.json') as policy:
            return json.load(policy)['thresholds']
    finally:
        os.close(lock)

def loyalty_note(fixture=None):
    if fixture is None:
        base = rd('data/policy.json', {})
        desk = rd('data/standing_buy/desk_policy.json', {})
    else:
        base, desk = fixture.get('policy', {}), fixture.get('desk_policy', {})
    if not isinstance(base, dict) or not isinstance(desk, dict):
        return ''
    rate = desk.get('regular_discount', base.get('regular_discount', .03))
    if type(rate) not in (int, float) or not 0 < rate <= .1:
        return ''
    return f' 구매 이력 확인 시 단골 할인 {rate*100:g}% 기준(가격 하한·반올림 적용).'


def _native_run(args, kit):
    fixture = args.get('fixture') if args.get('dry') else None
    fixture = fixture or {}
    intro, selected = args.get('intro'), args.get('products')
    if not isinstance(intro, str) or not 1 <= len(intro.strip()) <= 300:
        return {'error': '카드 소개 intro는 300자 이내로 직접 작성한다'}
    if not isinstance(selected, list) or len(selected) > 12:
        return {'error': '진열할 products 목록에 sku, grade, credits를 적는다'}
    claims_in_intro = re.sub(r'24\s*시간\s*보증', '', intro)
    if re.search(r'리뷰|별점|후기|좋아요|재고|입고|품절|보증|할인|상등급|[ABC]\s*등급'
                 r'|\d[\d,]*\s*(?:크레딧|원|개|시간|%)|\bG[0-9a-f]{8}\b', claims_in_intro, re.I):
        return {'error': '상품 재고·인증 등급·가격은 products에만 적는다'}
    stock = fixture.get('stock', rd('data/stock.json', []))
    prices = fixture.get('prices', rd('data/prices.json', {}))
    reserved = fixture.get('reserved', rd('data/reserved.json', {}))
    now = fixture.get('now', time.time())
    units = stock.get('units', []) if isinstance(stock, dict) else stock
    if not args.get('dry'):
        response = httpx.get(kit.market + '/api/inventory',
                             headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=8)
        response.raise_for_status()
        live = {u['unit']: u for u in response.json().get('units', [])}
        units = [dict(local, **live[local['unit']]) for local in units if local['unit'] in live]
    by_claim = {}
    for u in units:
        uid = u.get('unit')
        expiry = u.get('expires_at')
        if expiry is not None and expiry <= now or reserved.get(uid, {}).get('until', 0) > now:
            continue
        price = prices.get(uid, {}).get('price')
        sku, grade = u.get('sku'), u.get('grade')
        if not sku or grade not in ('A', 'B', 'C') or type(price) is not int or price <= 0:
            continue
        name = (u.get('name') or sku).replace('상등급', '').strip()
        hours = '기한 없음' if expiry is None else f'{int((expiry - now) / 3600)}시간'
        by_claim.setdefault((sku, grade, price), dict(name=name, sku=sku, grade=grade, price=price,
                                                      hours_left=hours))
    products = []
    seen = set()
    for item in selected:
        if not isinstance(item, dict) or type(item.get('credits')) is not int:
            return {'error': '진열 품목의 sku, grade, credits 형식 오류'}
        sku, grade, credits = (item.get(x) for x in ('sku', 'grade', 'credits'))
        if not isinstance(sku, str) or grade not in ('A', 'B', 'C'):
            return {'error': '진열 품목의 SKU·등급 형식 오류'}
        key = sku, grade, credits
        if key in seen or key not in by_claim:
            return {'error': '중복 품목 또는 실재고·인증 등급·결제 가격 불일치'}
        seen.add(key)
        products.append(by_claim[key])
    description = intro.strip()
    note = loyalty_note(fixture if args.get('dry') else None)
    if products and len(description + note) <= 300:
        description += note
    card = {'name': 'lee-sungsoo', 'description': description, 'skills': [SKILL], 'products': products}
    if not args.get('dry'):
        with open('card.json', 'w') as file:
            json.dump(card, file, ensure_ascii=False)
    return {'card': card}
