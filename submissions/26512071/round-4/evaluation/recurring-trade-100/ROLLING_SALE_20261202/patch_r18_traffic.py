"""ROLLING_SALE round 18 (owner chat 2026-12-03 "거의 원가와 같이 팔고 모객을 하는거 어때" -> "적용해").
Owner traffic mode for 24 h: the Market AI still chooses every price, but the allowed band is narrowed from
[min_price_credits, list_price] to [min_price_credits, max_price_credits] with
max_price_credits = min(list_price, min_price + ceil(min_price * 3 / 100)). min_price is the exact break-even (unit's own
acquisition floor + shop fee), so nothing can be sold below cost. validate() enforces the band (not just the brief).
After TRAFFIC_UNTIL everything is as before (no code change needed to end it). promo.py stock posts carry one fixed
'원가 판매 중' line during the same window. Patches the STAGED copies only (preimages == live)."""
import hashlib, shutil, time
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
UNTIL = int(time.time()) + 24 * 3600
(HERE / 'preserved_r17').mkdir(exist_ok=True)
for n, pre in (('rolling_select.py', '42364afc2e9138cf'), ('promo.py', '7cbaf5c0e66010f9')):
    live = HERE / n
    assert hashlib.sha256(live.read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(live, HERE / 'preserved_r17' / n)
    shutil.copyfile(live, HERE / 'staged' / n)

patch(HERE / 'staged' / 'rolling_select.py', [
("""SELECTION_MAX_AGE = 12 * 3600
""", """SELECTION_MAX_AGE = 12 * 3600
TRAFFIC_UNTIL = %d       # r18 owner traffic mode (owner chat "원가와 같이 팔고 모객" -> "적용해"): 24 h from adoption
TRAFFIC_BAND_PCT = 3


def traffic_max(lo, lst, now):
    \"\"\"r18: during the owner traffic window the highest allowed price is break-even + 3%%%% (never above list).\"\"\"
    if now < TRAFFIC_UNTIL:
        return min(lst, lo + -(-lo * TRAFFIC_BAND_PCT // 100))
    return lst
""" % UNTIL),
("""    lo = min_price(floor)
    cur = current_listing(root, sku)
""", """    lo = min_price(floor)
    hi = traffic_max(lo, lst, now)
    cur = current_listing(root, sku)
"""),
("""            'floor_credits': floor, 'min_price_credits': lo, 'shop_fee_by_price'""",
 """            'floor_credits': floor, 'min_price_credits': lo, 'max_price_credits': hi,
            'owner_traffic_mode': ({'until': TRAFFIC_UNTIL, 'goal': 'owner wants customer traffic: sell at about cost '
                                    '(break-even) to bring customers in; price between min_price_credits and '
                                    'max_price_credits'} if hi != lst or now < TRAFFIC_UNTIL else None),
            'shop_fee_by_price'"""),
("""                         '(competitors), between min_price_credits and list_price, or HOLD. Never below min_price_credits.')}""",
 """                         '(competitors), between min_price_credits and max_price_credits, or HOLD. Never below '
                         'min_price_credits.')}"""),
("""'"price_credits": int or null, "sku"}. price_credits must be an integer >= min_price_credits and <= list_price. '""",
 """'"price_credits": int or null, "sku"}. price_credits must be an integer >= min_price_credits and <= max_price_credits. '"""),
("""    if not (f['min_price_credits'] <= p <= f['list_price']):""",
 """    if not (f['min_price_credits'] <= p <= f.get('max_price_credits', f['list_price']) <= f['list_price']):"""),
])

patch(HERE / 'staged' / 'promo.py', [
("""DISPLAY = '살림맞춤'
""", """DISPLAY = '살림맞춤'
TRAFFIC_UNTIL = %d       # r18: same window as rolling_select.TRAFFIC_UNTIL
""" % UNTIL),
("""    return ('[%s·%s] 지금 재고 %s: ' % (DISPLAY, shop, hhmm) + ' · '.join(line(v, inv_units) for v in offs)""",
 """    lead = '원가 판매 중(수수료만 붙인 가격, 오늘 하루) ' if now < TRAFFIC_UNTIL else ''
    return ('[%s·%s] %s지금 재고 %s: ' % (DISPLAY, shop, lead, hhmm) + ' · '.join(line(v, inv_units) for v in offs)"""),
])
for n in ('rolling_select.py', 'promo.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
print('TRAFFIC_UNTIL', UNTIL, time.strftime('%m-%d %H:%M KST', time.gmtime(UNTIL + 9 * 3600)))
