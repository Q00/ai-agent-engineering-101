"""ROLLING_SALE round 9 (owner chat 2026-12-02 "경쟁가 보여줘"): the sealed Market AI price selection also sees what
OTHER shops ask for the same SKU. Source: the official market shop list (/api/shops: name, card url, stock per SKU) and
each stocking shop's PUBLIC agent card (products[].price). Card bytes are untrusted: only (shop name, grade A/B/C,
positive int price) are kept, no text is passed to the model. Bounded: <= 40 cards, 6 s each, parallel. A failure only
leaves the field empty (selection still runs). The Market AI still decides the price; bounds are unchanged
(min_price_credits .. list_price). Patches the STAGED rolling_select copy only (preimage == live 1731a60a...)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE = HERE / 'rolling_select.py'
ST = HERE / 'staged' / 'rolling_select.py'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest().startswith('1731a60ad94494cb')
(HERE / 'preserved_r8').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r8' / 'rolling_select.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""import hashlib, json, math, os, secrets, sqlite3, time, urllib.request
""", """import hashlib, json, math, os, re, secrets, sqlite3, time, urllib.request
"""),
("""def held_floor(root, u):
""", """OWN_SHOP = 'kimchyoungman'
_SHOP_NAME_RE = re.compile(r'^[^\\x00-\\x1f<>{}]{1,40}$')


def _get_json(url, timeout=6):
    import urllib.request
    req = urllib.request.Request(url, headers={'user-agent': 'round4-shop-price-survey'})
    with urllib.request.urlopen(req, timeout=timeout) as f:
        return json.loads(f.read(512 * 1024))


def competitor_prices(sku, market='https://market.ourolabs.ai', get=_get_json, max_cards=40):
    \"\"\"r9 (owner chat "경쟁가 보여줘"): public asking prices of OTHER shops for this SKU. Only (shop, grade, int price).\"\"\"
    from concurrent.futures import ThreadPoolExecutor
    shops = get(market.rstrip('/') + '/api/shops')
    shops = shops.get('shops') if isinstance(shops, dict) else shops
    stocking = [s for s in shops or [] if isinstance(s, dict) and s.get('name') != OWN_SHOP
                and isinstance(s.get('stock'), dict) and isinstance(s['stock'].get(sku), int) and s['stock'][sku] > 0]
    units = sum(s['stock'][sku] for s in stocking)
    stocking.sort(key=lambda s: -s['stock'][sku])

    def one(s):
        url = str(s.get('url') or '')
        if not url.startswith('https://'):
            return []
        try:
            c = get(url.rstrip('/') + '/.well-known/agent-card.json')
        except Exception:
            return []
        name = s['name'] if isinstance(s.get('name'), str) and _SHOP_NAME_RE.match(s['name']) else None
        return [{'shop': name, 'grade': p['grade'], 'price': p['price']} for p in (c.get('products') or [])
                if isinstance(p, dict) and p.get('sku') == sku and p.get('grade') in ('A', 'B', 'C')
                and type(p.get('price')) is int and 0 < p['price'] < 10 ** 7] if name and isinstance(c, dict) else []

    with ThreadPoolExecutor(8) as ex:
        offers = sorted((o for os_ in ex.map(one, stocking[:max_cards]) for o in os_), key=lambda o: o['price'])
    by_grade = {}
    for o in offers:
        by_grade.setdefault(o['grade'], []).append(o['price'])
    return {'shops_stocking_this_sku': len(stocking), 'units_in_other_shops': units,
            'public_card_prices': offers[:15],
            'lowest_public_price_by_grade': {g: min(v) for g, v in sorted(by_grade.items())},
            'note': 'most shops do not publish prices on their card; these are only the published ones'}


def held_floor(root, u):
"""),
("""            'market_history_by_grade': ledger_history(sku, now=now),
""", """            'market_history_by_grade': ledger_history(sku, now=now),
            'competitors': _competitors(sku),
"""),
("""            'question': ('Owner wants these existing units of this SKU sold (one price for the SKU). Choose the price most '
                         'likely to sell soon to an AI buyer given grade history, between min_price_credits and '
                         'list_price, or HOLD. Never below min_price_credits.')}
""", """            'question': ('Owner wants these existing units of this SKU sold (one price for the SKU). Choose the price most '
                         'likely to sell soon to an AI buyer given grade history and the competitors\\' published prices '
                         '(competitors), between min_price_credits and list_price, or HOLD. Never below min_price_credits.')}


def _competitors(sku):
    try:
        return competitor_prices(sku)
    except Exception as e:
        return {'unavailable': type(e).__name__}
"""),
])
print('r9 staged rolling_select:', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
