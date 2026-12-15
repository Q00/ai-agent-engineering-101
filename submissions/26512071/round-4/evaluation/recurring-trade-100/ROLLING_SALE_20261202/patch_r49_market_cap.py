"""ROLLING_SALE round 49 (owner chat 2026-12-09 "시장가로 낮춰"): the Market AI re-price may not exceed the market price.
rolling_select.facts(): max_price_credits = min(previous max, max(min_price_credits, market median sale price of this SKU
over the last 24 h from the public ledger)). The median comes from the r47 sell-through state (D/CONTINUOUS_BUY_STATE/
market_sellthrough_state.json, refreshed by every buy window); a state older than 2 h or fewer than 3 sales of the SKU
-> no market cap (previous bounds). min_price_credits (break-even above the paid floor) is never lowered, so nothing is
listed below cost. The price is still chosen by the Market AI (validate() unchanged: min <= p <= max <= list).
Preimage == live rolling_select a73240a59a97913f."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
n = 'rolling_select.py'
(HERE / 'preserved_r48').mkdir(exist_ok=True)
assert hashlib.sha256((HERE / n).read_bytes()).hexdigest().startswith('a73240a59a97913f'), n
shutil.copyfile(HERE / n, HERE / 'preserved_r48' / n)
shutil.copyfile(HERE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""FACTS_MARK = 'FACTS_JSON:'
""", """FACTS_MARK = 'FACTS_JSON:'
# r49 owner chat "시장가로 낮춰": max price = market median sale price (24 h, public ledger), never below break-even
SELLTHROUGH_STATE = ROOT / 'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/CONTINUOUS_BUY_STATE/market_sellthrough_state.json'
MARKET_CAP_MAX_AGE_S = 2 * 3600
MARKET_CAP_MIN_SALES = 3


def market_median(sku, now=None, path=None):
    \"\"\"-> {'median_sale_24h', 'sales_24h'} or None (stale/missing state or too few sales).\"\"\"
    now = time.time() if now is None else now
    try:
        s = json.loads(Path(path or SELLTHROUGH_STATE).read_text(encoding='utf-8'))
        if now - float(s.get('ok_at') or 0) > MARKET_CAP_MAX_AGE_S:
            return None
        a = sorted(int(x[2]) for x in s.get('settles') or [] if x[1] == sku and now - x[0] <= 86400 and int(x[2]) > 0)
    except (OSError, ValueError, TypeError, IndexError, KeyError):
        return None
    if len(a) < MARKET_CAP_MIN_SALES:
        return None
    m = a[len(a) // 2] if len(a) % 2 else (a[len(a) // 2 - 1] + a[len(a) // 2]) // 2
    return {'median_sale_24h': m, 'sales_24h': len(a)}


def market_cap(lo, hi, mm):
    \"\"\"r49: cap hi at the market median, but never below lo (break-even) and never above the previous hi.\"\"\"
    if not mm:
        return hi
    return min(hi, max(lo, mm['median_sale_24h']))
"""),
("""    lo = min_price(floor)
    hi = traffic_max(lo, lst, now)
""", """    lo = min_price(floor)
    hi = traffic_max(lo, lst, now)
    mm = market_median(sku, now)
    hi = market_cap(lo, hi, mm)
"""),
("""            'shop_fee_by_price': {str(p): fee(p) for p in sorted({lo, lst})},""",
 """            'owner_market_price_cap': ({'owner_chat': '시장가로 낮춰', 'market_median_sale_24h': mm['median_sale_24h'],
                                        'market_sales_24h': mm['sales_24h'],
                                        'rule': 'max_price_credits = market median sale price of this SKU over the last '
                                                '24 h (public ledger), never below min_price_credits (break-even)'}
                                       if mm else None),
            'shop_fee_by_price': {str(p): fee(p) for p in sorted({lo, lst})},"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
