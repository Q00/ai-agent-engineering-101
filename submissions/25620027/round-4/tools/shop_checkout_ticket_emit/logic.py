from pathlib import Path
import runpy
import hashlib,json,re
from uuid import uuid4

MARKET_GRADE_ONLY=re.compile(r"(?:시장\s*(?:서명\s*)?(?:인증서|확인서)(?:\s*원본)?|cert\.cert\.grade).{0,42}(?:필수|에만|만\s*(?:구매|결제|인정)|아니면.{0,8}(?:안\s*사|구매하지|결제하지))",re.I)


HOLD_MARKER='short-hold-119.json'


def hold_value(raw):
    # 결제서를 내준 단위를 붙잡아 두는 시간(초). 표식이 없거나 값이 120~600 정수가 아니면 지금까지와 같은 600.
    try:value=json.loads(raw).get('seconds')
    except (ValueError,AttributeError):return 600
    return value if type(value) is int and 120<=value<=600 else 600


def hold_seconds(root):
    try:return hold_value((root/HOLD_MARKER).read_bytes())
    except OSError:return 600


def emit(kit,task,group_stock,prices,cap,budget,spent,holds,root,now,policy,text,lines,checks,rows,tickets,
         ab,accepted_c,denied,codes,verify,block,*,loyal_113=None,keep_standard_hold=False):
    issued=0
    hold=hold_seconds(root)
    for u in group_stock:
        if issued>=cap:break
        uid,sku,grade=u['unit'],u['sku'],u['grade']; q=prices[uid];amount=q['price']
        if type(budget) is int and spent+amount>budget:continue
        warranty=({'A':24,'B':12,'C':0}[grade] if u.get('kind')!='food' else 1)
        life=policy['hours'](u['expires_at']-now) if u.get('expires_at') else '해당 없음'
        cert=u.get('cert')
        proof=cert.get('cert') if isinstance(cert,dict) else None
        food_grade=u.get('kind')=='food' and isinstance(proof,dict) and proof.get('grade') is None
        if not cert:
            block(root,'unit_certificate_mismatch',now,task)
            continue
        loyalty=loyal_offer_113(root,loyal_113,q,grade,now)
        if loyalty:
            amount=loyalty['price']
        line=f"{u.get('name') or sku} ({sku}) · {grade}등급 · 유통기한 {life} · 보증 {warranty}시간 · 단가 {amount:,} credits"
        payload={'id':str(uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'task':task,'unit':uid,'item':sku,
                 'price':amount,'iat':now,'cert':cert,'claim':grade,'currency':'credits','warranty_hours':warranty}
        if food_grade:
            payload['grade']=grade
        helper=sealed()
        if helper['reserve_trial'](root,payload,now):
            payload['private']=True
        token=kit.sign_jwt(payload,'shop')
        if not verify(token,payload,kit.address('shop')):
            block(root,'shop_signature_mismatch',now,task)
            continue
        # Keep the 119b exclusions on the existing ten-minute lease.
        lease=600 if keep_standard_hold or sku=='G4e4eabdb' else hold
        holds[uid]={'task':task,'until':min(now+lease,u.get('expires_at') or now+lease),'sku':sku,'grade':grade}
        digest=hashlib.sha256(token.encode()).hexdigest()
        helper['record_trial'](root,payload,digest)
        record={k:payload[k] for k in ('id','shop_url','unit','item','price','warranty_hours')}
        if payload.get('private') is True:
            record['private']=True
        if q.get('reference')=='disposal_auto_45':
            record['disposal_45_cost']=u['cost']
            record['disposal_45']=True
        with (root/'checkout-index.jsonl').open('a') as f:
            f.write(json.dumps({**record,'digest':digest,'grade':grade,'ts':now,
                                'eligible_ab':sku in ab,'c_opt_in':accepted_c,
                                'declined_in_task':sku in denied})+'\n')
        if q.get('reference')=='food_clearance':
            with (root/'food-clearance-checkouts.jsonl').open('a') as f:
                f.write(json.dumps({'ts':now,'sku':sku,'unit':uid,'digest':digest,'price':amount,
                                    'cost':u['cost'],'remaining_seconds':u['expires_at']-now})+'\n')
        rows.append({'sku':sku,'unit':uid,'grade':grade,'price':amount,'category':u.get('category'),
                     'ladder':q.get('ladder',[]),'consent_c':grade=='C','expiry_ack':True,
                     'direct_requested':sku.casefold() in codes})
        tickets.append({'sku':sku,'unit':uid,'checkout_jwt':token})
        lines.append(line);spent+=amount;issued+=1
        if loyalty:
            pct=loyalty['actual_bp']/100
            lines.append(f"연속 {loyalty['streak']}일째 단골 {pct:.2f}% 적용 · {loyalty['maximum_day']}일 연속부터 최대 3.5%")
        if food_grade and MARKET_GRADE_ONLY.search(text) and issued==1:
            lines.append('시장 확인서 원본의 등급란은 비어 있습니다. 위 등급은 가게가 서명한 결제서에 표시됩니다.')
        note=str(q.get('note') or '').strip()
        if issued==1 and note and note!='제시가 수락':lines.append(note)
    return spent,issued


def run(args,kit):
    return {'mode':'unchanged shop checkout construction and recording'}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))


"""113 helpers for verified shop purchase dates and bounded quote discounts."""
from datetime import date, datetime, timedelta, timezone
import fcntl
from hashlib import sha256
import json
import os
import unicodedata

KST = timezone(timedelta(hours=9))
DAILY_LIMIT_CREDITS = 30_000
NAME_INTERVAL_SECONDS = 3600
TIERS = ((8, 350), (7, 340), (6, 330), (5, 320), (4, 310), (1, 300))
LEGACY_TIERS = ((5, 350), (3, 325), (1, 300))


def identity(value):
    if not isinstance(value, str):
        return None
    name = unicodedata.normalize('NFKC', value).strip().casefold()
    if not 1 <= len(name) <= 70:
        return None
    return sha256(name.encode()).hexdigest()


def kst_day(now):
    return datetime.fromtimestamp(now, KST).date()


def checkout_days(sales, through):
    buyers = {}
    for row in sales:
        stamp = row.get('ts')
        if row.get('ours') is not True or type(stamp) not in (int, float) or not 0 < stamp <= through:
            continue
        key = identity(row.get('buyer'))
        if key is not None:
            buyers.setdefault(key, set()).add(kst_day(stamp).isoformat())
    return {'through': through, 'buyers': {key: sorted(days) for key, days in buyers.items()}}


def buyer_days(cache, name, now, minimum_through):
    key = identity(name)
    through = cache.get('through')
    if key is None or type(through) not in (int, float) or not minimum_through <= through <= now:
        return set()
    try:
        return {date.fromisoformat(day) for day in cache['buyers'].get(key, ())}
    except (KeyError, TypeError, ValueError, AttributeError):
        return set()


def eligible_streak(days, today, starts):
    if today < starts or not any(day <= today for day in days):
        return 0
    yesterday = today - timedelta(days=1)
    streak = 1
    while yesterday >= starts and yesterday in days:
        streak += 1
        yesterday -= timedelta(days=1)
    return streak


def candidate(quote, request, grade, dates, start, now, *, tiers=TIERS):
    if (grade not in ('A', 'B') or request.get('qty', 1) != 1 or request.get('exact_price')
            or request.get('bid') is not None or request.get('alternative') or quote.get('near_disposal_45')
            or quote.get('approved_below_cost') or quote.get('reference') in
            ('food_clearance', 'forum_clearance', 'stepped_discount', 'disposal_auto_45')
            or quote.get('discount_applied')):
        return None
    price = quote.get('price')
    floor = quote.get('floor')
    economic = quote.get('economic_floor', floor)
    if not all(type(amount) is int and amount > 0 for amount in (price, floor, economic)):
        return None
    streak = eligible_streak(dates, kst_day(now), start)
    if not streak:
        return None
    bp = next(rate for minimum, rate in tiers if streak >= minimum)
    net = max(floor, economic, (price * (10_000 - bp) + 9_999) // 10_000)
    savings = price - net
    if not 0 < savings <= DAILY_LIMIT_CREDITS:
        return None
    actual_bp = savings * 10_000 // price
    return {'from': price, 'price': net, 'credits': savings, 'streak': streak,
            'actual_bp': actual_bp, 'maximum_day': tiers[0][0]}


def reserve(root, name, offer, now):
    """Reserve the actual quoted savings before any discounted checkout is signed."""
    key = identity(name)
    value = offer.get('credits')
    if key is None or type(value) is not int or not 0 < value <= DAILY_LIMIT_CREDITS:
        return False
    day = kst_day(now).isoformat()
    journal = root / 'loyal-113.jsonl'
    try:
        with (root / 'loyal-113.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            used = 0
            if journal.is_file():
                with journal.open() as existing:
                    for line in existing:
                        row = json.loads(line)
                        if type(row['credits']) is not int or not 0 < row['credits'] <= DAILY_LIMIT_CREDITS:
                            return False
                        if row['name'] == key and 0 <= now - row['at'] < NAME_INTERVAL_SECONDS:
                            return False
                        if row['date'] == day:
                            used += row['credits']
            if used + value > DAILY_LIMIT_CREDITS:
                return False
            row = {'at': int(now), 'date': day, 'name': key, 'credits': value,
                   'previous_price': offer['from'], 'price': offer['price'], 'actual_bp': offer['actual_bp']}
            with journal.open('a') as output:
                output.write(json.dumps(row, separators=(',', ':')) + '\n')
                output.flush()
                os.fsync(output.fileno())
            return True
    except (OSError, ValueError, TypeError, KeyError):
        return False


LOYAL_FIXED_PRICE=re.compile(r"(?<!\w)(?:[0-9][0-9,]*\s*(?:원|credits|크레딧)|₩\s*[0-9])",re.I)

def loyal_offer_113(root, context, price, grade, now):
    try:
        marker=root/'loyal-discount-113.json'
        if not context or not marker.is_file():
            return None
        cfg=json.loads(marker.read_bytes())
        if cfg.get('enabled') is not True:
            return None
        tiers=next((schedule for schedule in (TIERS,LEGACY_TIERS)
                    if cfg.get('tiers')==[list(pair) for pair in reversed(schedule)]),None)
        if tiers is None:
            return None
        if identity(context['name']) in {identity(name) for name in cfg.get('exclude',())}:
            return None
        history=json.loads((root/'loyal-streak.json').read_bytes())
        days=buyer_days(history,context['name'],now,now-600)
        offer=candidate(price,context,grade,days,date.fromisoformat(cfg['start_kst_date']),now,tiers=tiers)
        return offer if offer and reserve(root,context['name'],offer,now) else None
    except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):
        return None
