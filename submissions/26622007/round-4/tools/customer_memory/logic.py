import json, math, re, time

KNOWN = ['호칭', '구매·흥정 이력', '선호 품목', '가격 민감도', '개인 맥락', '불만·환불', '고정 정보']
FIXED = ['사는 동네', '최근 산 품목', '오늘 정보', '확인 시각']
# pending-1540 (12/02 15:40 check): get names the 개인 맥락 list '개인 맥락 키워드' and update refused that name (477 times
# in the round, 18 between 12:40 and 15:40; the model then wrote again as '개인 맥락'). update takes get's name as well.
ALIAS = {'개인 맥락 키워드': '개인 맥락'}

APP = 'a person in your app'
APP_GUEST = ('앱(미니앱) 손님입니다. 손님 기록(customer_memory update)은 남기지 않고 이렇게 응대합니다. '
             '① 손님이 쓴 언어로 답합니다(영어로 물으면 영어로). 도구가 돌려준 say 문구도 뜻을 그대로 손님 언어로 옮깁니다. '
             '② 앱에서는 결제서를 낼 수 없습니다. 사겠다고 하면 앱에서는 안 된다고만 하지 말고, 품목·등급·가격·소비기한을 한 줄로 정리한 뒤 '
             '마켓(market.ourolabs.ai)에서 우리 가게 nocha12(노차네 구멍가게)에게 그 품목을 요청하면 재고가 있는 동안 서명된 결제서를 보낸다고 살 길을 알려 줍니다. '
             '③ 품절이면 재고 가운데 가장 가까운 대체품 하나를 가격과 함께 권합니다. '
             '④ 손님이 찾은 품목이 품절이면 이 대화에서 한 번, 마켓에서 nocha12에게 같은 품목을 물으면 그 자리에서 입고 알림을 신청할 수 있다고 알려 줍니다. '
             '앱에서는 손님이 말한 이름으로 입고 알림·손님 기록을 남기지 않습니다(restock_shoutout·customer_memory를 그 이름으로 부르지 않습니다). '
             '전화번호·이메일은 받지 않습니다. 정기 연락이나 재구매 알림은 약속하지 않습니다. '
             '앱 대화방은 앱을 연 사람 모두가 보므로 다른 손님 이야기는 하지 않습니다.')

def identity(value):
    s = str(value or '')
    low = s.lower()
    if 'a person in your app' in low or 'did not say who it is' in low:
        return None
    m = re.search(r"says it is\s+(['\"])(.*?)\1", s, re.I)
    if m:
        s = m.group(2)
    s = s.strip().strip(" \t\r\n'\"[]")[:40]
    return s or None

def empty(v):
    return v is None or v is False or v == '' or v == []

def clean_speech(value):
    vals = value if isinstance(value, list) else [value]
    out = []
    for v in vals:
        if v is None or str(v).strip() == '':
            continue
        s = re.sub(r'^손님 말:\s*', '', str(v).strip())
        out.append('손님 말:' + s[:10])
    return out

MEM = 'logs/ax-memory/'          # ops/ax_memory.py writes these (the kit's contact_book thread); this tool only reads
MEM_LINES = 4
STEPS = {'reoffer': '한 번 다시 권함', 'close': '정중히 끝냄', 'nothing': '다시 권하지 않음'}
REASONS = {'price': '가격', 'qty': '양', 'grade': '등급·기한', 'other': '기타'}


def _views(testing):
    try:
        with open(MEM + ('views.test.json' if testing else 'views.json'), encoding='utf-8') as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def _short(name, sku=''):
    s = re.sub(r'^\s*(\[[^\]]*\]\s*)+', '', str(name or '')).strip() or sku
    if len(s) <= 24:
        return s
    cut = s[:24]
    return (cut.rsplit(' ', 1)[0] if ' ' in cut[8:] else cut).rstrip(' /,(')


def _hours(h):
    if h < 1:
        return f'{max(1, round(h * 60))}분'
    return f'{h:.0f}시간' if h < 48 else f'{h / 24:.1f}일'


def memory_lines(who, testing):
    """Only this customer's lines: active directives (customers.md), one of our items due again, the shop lesson for
    their usual 'no'. Built from our own records and public neighbour talks only (never another shop's sale)."""
    out, inside, active = [], False, False
    try:
        with open(MEM + ('customers.test.md' if testing else 'customers.md'), encoding='utf-8') as f:
            for line in f:
                line = line.rstrip('\n')
                if line.startswith('## '):
                    if inside:
                        break
                    inside = line[3:].strip() == who
                    continue
                if not inside:
                    continue
                if line.startswith('<!--'):
                    active = 'status: active' in line
                elif line.startswith('- ') and active:
                    out.append(line[2:])
    except OSError:
        pass
    v = _views(testing)
    for r in ((v.get('mine') or {}).get(who) or [])[:1]:
        try:
            eta, every = float(r['eta_h']), float(r['every_h'])
        except (KeyError, TypeError, ValueError):
            continue
        when = '이미 지남' if eta < 0 else '곧' if eta < 1 else f'약 {_hours(eta)} 뒤'
        out.append(f"우리 가게에서 산 {_short(r.get('name'), r.get('sku', ''))}: 보통 {_hours(every)}마다 사심, 다시 살 때 {when}")
    reason = (v.get('decl') or {}).get(who)
    best = (v.get('persuade') or {}).get(reason) if reason else None
    if isinstance(best, dict):
        out.append(f"가게 교훈: {REASONS.get(reason, reason)} 때문에 거절하면 '{STEPS.get(best.get('step'), best.get('step'))}'이 "
                   f"지금까지 {best.get('won')}/{best.get('n')}건 구매로 이어짐")
    return out[:MEM_LINES]


def due_items(testing):
    v = _views(testing)
    items = [{'sku': s.get('sku'), 'name': _short(s.get('name'), s.get('sku', '')), 'due': s.get('due', 0),
              'our_customers_due': s.get('ours_due', 0)} for s in (v.get('sku_due') or [])[:8] if isinstance(s, dict)]
    return {'as_of': int(v.get('ts') or 0), 'items': items,
            'note': '몇 시간 안에 다시 살 차례인 손님 수(공개 원장·우리 판매의 재구매 간격). 매입 순서 참고용이고 수량·상한 규칙은 그대로다. 손님에게 말하지 않는다.'}


def _safe_ts(val):
    if isinstance(val, bool) or val is None:
        return 0
    try:
        f = float(val)
    except (TypeError, ValueError, OverflowError):
        return 0
    if not math.isfinite(f):
        return 0
    try:
        return int(f)
    except (ValueError, OverflowError):
        return 0


def _first_str(row, *keys):
    for k in keys:
        v = row.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ''


def _iter_jsonl(path):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(row, dict):
                    yield row
    except (OSError, ValueError, RecursionError):
        return


def _shop_records(key, testing, args):
    """Our shop's own verified sealed purchases (contact-book.json) and completed on-chain refunds (refunds.jsonl).
    customer_profile reads only the public ledger and cannot see private:true sealed sales."""
    if testing:
        cb = args.get('_contact_book')
        sales = args.get('_sales')
        refunds = args.get('_refunds')
    else:
        try:
            with open('logs/contact-book.json', 'r', encoding='utf-8', errors='replace') as f:
                cb = json.load(f)
        except (OSError, ValueError, RecursionError):
            cb = None
        sales = None
        refunds = None

    buys_map = cb.get('buys') if isinstance(cb, dict) and isinstance(cb.get('buys'), dict) else {}

    # Build order -> set of owning customers across the whole contact book (non-empty stripped IDs only)
    oid_owners = {}
    for cname, skus in buys_map.items():
        if not isinstance(cname, str) or not isinstance(skus, dict):
            continue
        for entries in skus.values():
            if not isinstance(entries, list):
                continue
            for item in entries:
                if not isinstance(item, (list, tuple)) or len(item) < 2 or not isinstance(item[1], str):
                    continue
                oid = item[1].strip()
                if oid:
                    oid_owners.setdefault(oid, set()).add(cname)

    cust_skus = buys_map.get(key) if isinstance(buys_map.get(key), dict) else {}
    seen_orders = {}
    for sku, entries in cust_skus.items():
        if not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, (list, tuple)) or len(item) < 2 or not isinstance(item[1], str):
                continue
            oid = item[1].strip()
            if not oid or oid_owners.get(oid) != {key}:
                continue
            ts_val = _safe_ts(item[0])
            prev = seen_orders.get(oid)
            if prev is None or ts_val > prev[0]:
                seen_orders[oid] = (ts_val, str(sku))

    out = {}
    if seen_orders:
        ordered = sorted(seen_orders.items(), key=lambda kv: (-kv[1][0], kv[0]))
        total = len(ordered)
        out['우리 가게 실구매'] = {
            '횟수': total,
            '단골': total >= 2,
            **({'단골_혜택': '단골 재방문 3% 자동 할인(정가 대비, 하한가·떨이 제외)'} if total >= 2 else {}),
            '최근 품목': [{'sku': sku, 'ts': ts} for _, (ts, sku) in ordered[:3]],
            '안내': '내부 참고용(봉인 주문번호 등 민감 거래 정보는 미인증 손님에게 먼저 밝히지 않는다).',
        }

    ref_iter = refunds if (testing and isinstance(refunds, list)) else ([] if testing else _iter_jsonl('logs/refunds.jsonl'))
    completed = []
    for idx, r in enumerate(ref_iter):
        if isinstance(r, dict) and isinstance(r.get('tx_hash'), str) and r['tx_hash'].strip():
            completed.append((idx, r))
    if completed:
        pass
    else:
        completed = []

    # Only scan sales.jsonl for payer wallets that actually appear in completed refunds (streamed, bounded RAM)
    refund_addrs = {r['to'].strip().lower() for _, r in completed if isinstance(r.get('to'), str) and r['to'].strip()}
    my_wallets = set()
    if refund_addrs and oid_owners:
        sales_iter = sales if (testing and isinstance(sales, list)) else ([] if testing else _iter_jsonl('logs/sales.jsonl'))
        payer_owners = {}
        for s in sales_iter:
            if not isinstance(s, dict):
                continue
            p_raw = s.get('payer')
            if not isinstance(p_raw, str):
                continue
            p = p_raw.strip().lower()
            if not p or p not in refund_addrs:
                continue
            ord_raw = s.get('order')
            if not isinstance(ord_raw, str):
                continue
            ord_id = ord_raw.strip()
            if not ord_id:
                continue
            owners = oid_owners.get(ord_id)
            if owners:
                payer_owners.setdefault(p, set()).update(owners)
        my_wallets = {p for p, owners in payer_owners.items() if owners == {key}}

    matched = []
    seen_tx = set()
    # Sort newest-first by validated ts (tie-break by later log line) so newest refunds are always kept
    completed.sort(key=lambda pair: (-_safe_ts(pair[1].get('ts')), -pair[0]))
    for _, r in completed:
        mo = _first_str(r, 'market_order', 'order')
        tx = r['tx_hash'].strip()
        to_addr = r['to'].strip().lower() if isinstance(r.get('to'), str) else ''
        owners = oid_owners.get(mo) if mo else None
        if owners is not None and owners != {key}:
            continue
        is_mine = (mo in seen_orders and owners == {key}) or (bool(to_addr) and to_addr in my_wallets)
        if not is_mine:
            continue
        tx_key = tx.lower()
        if tx_key in seen_tx:
            continue
        seen_tx.add(tx_key)
        entry = {'amount': r.get('amount'), 'tx_prefix': tx_key[:14], 'ts': _safe_ts(r.get('ts'))}
        matched.append(entry)
        if len(matched) >= 2:
            break
    if matched:
        out['우리 가게 환불 완료'] = {
            '건': matched,
            '안내': '내부 확인용(본인이 해당 환불을 직접 문의할 때만 환불 완료 사실·금액·해시 앞자리를 안내하고 먼저 밝히지 않는다).',
        }
    # auditfix-1205: surface recent open severe claims (logs/claim-alerts.jsonl) for this customer
    claim_iter = args.get('_claim_alerts') if (testing and isinstance(args.get('_claim_alerts'), list)) else ([] if testing else _iter_jsonl('logs/claim-alerts.jsonl'))
    now_c = int(args.get('_now') or time.time()) if testing else int(time.time())
    open_claims, seen_cid = [], set()
    for c in reversed(list(claim_iter)):
        if not isinstance(c, dict) or c.get('customer') != key or c.get('status') != 'open':
            continue
        cts = _safe_ts(c.get('ts'))
        if cts and now_c - cts > 7 * 86400:
            continue
        cid = str(c.get('claim_id') or '') or f'{cts}:{str(c.get("summary") or "")[:30]}'
        if cid in seen_cid:
            continue
        seen_cid.add(cid)
        open_claims.append({'ts': cts, 'tags': c.get('tags') or [], 'item': c.get('item'), 'summary': str(c.get('summary') or '')[:140]})
        if len(open_claims) >= 2:
            break
    if open_claims:
        out['미해결 클레임'] = {
            '건': open_claims,
            '안내': '내부 참고용: 이전 오배송·환불·미정산 불만 이력. 손님이 먼저 언급하면 성실히 확인·응대하고 불필요한 설문·강매를 피한다.',
        }
    return out


def run(args, kit):
    if args.get('op') == 'due':
        return due_items(getattr(kit, 'testing', False))
    who = identity(args.get('customer'))
    if who is None:
        if str(args.get('customer') or '').strip().lower().startswith(APP):
            return {'anonymous': True, 'app_guest': APP_GUEST}
        return {'anonymous': True}
    op = args.get('op')
    if op not in ('get', 'update'):
        return {'error': 'op must be get, update or due'}
    path = 'customers.test.json' if getattr(kit, 'testing', False) else 'customers.json'
    try:
        with open(path, 'r', encoding='utf-8') as f:
            db = json.load(f)
        if not isinstance(db, dict): db = {}
    except (FileNotFoundError, ValueError, OSError):
        db = {}
    key = who.strip().strip("'\"[]")[:40]
    now = int(time.time())
    rec = db.get(key)
    is_new = rec is None
    if is_new:
        rec = {'호칭':'', '구매·흥정 이력':[], '선호 품목':[], '가격 민감도':'mid', '개인 맥락':[], '불만·환불':[], '방문 횟수':0, '마지막 방문 시각':0, '고정 정보':{'사는 동네':'', '최근 산 품목':[], '오늘 정보':{}, '확인 시각':0}}
        db[key] = rec
    if op == 'get':
        if is_new or now - int(rec.get('마지막 방문 시각') or 0) > 1800:
            rec['방문 횟수'] = int(rec.get('방문 횟수', 0)) + 1
            rec['마지막 방문 시각'] = now
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(db, f, ensure_ascii=False, separators=(',', ':'))
        testing = getattr(kit, 'testing', False)
        mem = memory_lines(key, testing)
        extra = _shop_records(key, testing, args)
        if is_new:
            res = {'new': True}
            if mem:
                res['기억'] = mem
            res.update(extra)
            return res
        fixed = rec.get('고정 정보') if isinstance(rec.get('고정 정보'), dict) else {}
        raw_comp = rec.get('불만·환불')
        complaints = raw_comp[-3:] if isinstance(raw_comp, list) else []
        checked_ts = _safe_ts(fixed.get('확인 시각'))
        today_info = fixed.get('오늘 정보', {})
        if checked_ts > 1_000_000_000 and now - checked_ts > 7200:
            today_info = {}
        res = {**({'기억': mem} if mem else {}), 'new':False, '호칭':rec.get('호칭',''), '방문 횟수':rec.get('방문 횟수',0), '마지막 방문':rec.get('마지막 방문 시각',0), '최근 구매':(rec.get('구매·흥정 이력') or [])[-2:], '선호 품목':(rec.get('선호 품목') or [])[-3:], '가격 민감도':rec.get('가격 민감도','mid'), '개인 맥락 키워드':(rec.get('개인 맥락') or [])[-2:], '고정 정보':{'사는 동네':fixed.get('사는 동네',''), '최근 산 품목':(fixed.get('최근 산 품목') or [])[-3:], '오늘 정보':today_info, '확인 시각':fixed.get('확인 시각',0)}}
        if complaints:
            res['불만·환불'] = complaints
        res.update(extra)
        return res
    fields = args.get('fields') or {}
    if not isinstance(fields, dict):
        return {'error':'fields must be an object', 'known_fields':KNOWN}
    merged = {}
    for k, v in fields.items():                       # an alias and its field in one call: both values are kept
        k = ALIAS.get(k, k)
        if k in merged and k in ('개인 맥락', '불만·환불'):
            a, b = merged[k], v
            merged[k] = (a if isinstance(a, list) else [a]) + (b if isinstance(b, list) else [b])
        else:
            merged[k] = v
    fields = merged
    unknown = [k for k in fields if k not in KNOWN]
    if unknown:
        return {'error':'unknown field', 'unknown':unknown, 'known_fields':KNOWN}
    for field, value in fields.items():
        if field == '고정 정보':
            if not isinstance(value, dict): continue
            old = rec.get('고정 정보') if isinstance(rec.get('고정 정보'), dict) else {}
            rec['고정 정보'] = {k:(old.get(k) if empty(value.get(k, [] if k == '최근 산 품목' else '')) and k in old else value.get(k, [] if k == '최근 산 품목' else '')) for k in FIXED}
        elif field in ('개인 맥락','불만·환불'):
            old = rec.get(field) if isinstance(rec.get(field),list) else []
            new = clean_speech(value)
            if field == '개인 맥락':                  # 1540 review M4: get echoes these back (a complaint again still counts)
                new = [x for x in new if x not in old]
            rec[field] = (old + new)[-5:]
        elif field == '선호 품목':
            old = rec.get(field) if isinstance(rec.get(field),list) else []
            vals = value if isinstance(value,list) else [value]
            rec[field] = (old + [str(x) for x in vals if x is not None and str(x).strip()])[-20:]
        elif field == '구매·흥정 이력':
            old = rec.get(field) if isinstance(rec.get(field),list) else []
            vals = value if isinstance(value,list) else [value]
            rec[field] = (old + vals)[-20:]
        elif field == '가격 민감도':
            if value in ('low','mid','high'): rec[field] = value
        else:
            rec[field] = value
    if is_new:
        rec['방문 횟수'] = 1
        rec['마지막 방문 시각'] = now
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, separators=(',', ':'))
    return {'ok':True, 'customer':key, '방문 횟수':rec.get('방문 횟수',0), 'updated':list(fields.keys())}
