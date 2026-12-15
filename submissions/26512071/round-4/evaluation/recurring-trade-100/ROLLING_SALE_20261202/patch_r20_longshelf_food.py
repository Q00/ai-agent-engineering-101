"""ROLLING_SALE round 20 (owner chat 2026-12-03 "유통기한 30일 이상 식품도 사게 해줘").
r7 (owner 12-02 "비식품만 사") limited the auto-buyer's catalog search to kind 'goods' because of expiry risk.
Public-ledger benchmark (12-03): goods demand is almost only 크리넥스; long-shelf food (catalog shelf_hours 720) has
0-2% market-wide expiry (쌀 5kg 315/day, 둥굴레차 103/day, 쌀 2kg 87/day, 커피 46/day ...), short-shelf food 13-28%.
Owner policy now: goods OR food whose catalog shelf_hours >= 720 (30 days). The Market AI still picks SKU/qty/price;
the code filter (owner_buyable) and the stage-1 policy line are the only changes. Food with unknown shelf_hours is
excluded. Patches the STAGED copy only (preimage == live fe33c18e57f5f0e0)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'decision_transport_launch.py'
ST = HERE / 'staged' / 'decision_transport_launch.py'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest().startswith('fe33c18e57f5f0e0')
(HERE / 'preserved_r19').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r19' / 'decision_transport_launch.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""OWNER_BUY_KINDS = frozenset({'goods'})


def owner_buyable(catalog):
    \"\"\"Owner policy filter (not a pick): catalog rows the owner allows the Market AI to choose from.\"\"\"
    return [c for c in catalog if isinstance(c, dict) and c.get('kind') in OWNER_BUY_KINDS]
""", """OWNER_BUY_KINDS = frozenset({'goods'})
# ROLLING_SALE r20 (owner chat 2026-12-03 "유통기한 30일 이상 식품도 사게 해줘"): plus food with shelf >= 30 days.
OWNER_FOOD_MIN_SHELF_HOURS = 720


def owner_buyable(catalog):
    \"\"\"Owner policy filter (not a pick): catalog rows the owner allows the Market AI to choose from.\"\"\"
    def ok(c):
        if c.get('kind') in OWNER_BUY_KINDS:
            return True
        h = c.get('shelf_hours')
        return (c.get('kind') == 'food' and isinstance(h, (int, float)) and not isinstance(h, bool)
                and h >= OWNER_FOOD_MIN_SHELF_HOURS)
    return [c for c in catalog if isinstance(c, dict) and ok(c)]
"""),
("""            + 'OWNER POLICY: we buy ONLY non-perishable goods (catalog kind "goods": household, cleaning, kitchen, '
            'electric, bedding etc.). Food never appears in the catalog search, so search only for non-food needs.\\n'""",
 """            + 'OWNER POLICY: we buy non-perishable goods (catalog kind "goods": household, cleaning, kitchen, '
            'electric, bedding etc.) AND long-shelf food only (catalog shelf life 30 days or more, e.g. rice, tea, '
            'coffee, bottled water, snacks, dried/packaged food). Fresh or short-shelf food never appears in the catalog '
            'search, so do not search for fresh produce, fish, tofu or other short-shelf food.\\n'"""),
])
print('staged decision_transport_launch', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
