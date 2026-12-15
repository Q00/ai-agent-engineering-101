"""ROLLING_SALE round 7 (owner chat 2026-12-02 "비식품만 사"): the auto-buyer only buys NON-PERISHABLE goods.
Food carries expiry risk the owner no longer accepts. The Market AI still decides which SKU / qty / resale price; the
owner only narrows the catalog it may search: stage-1 is told the policy, and the code-side literal catalog search
returns only kind 'goods' rows, so stage-2 CANDIDATES (enforced again by batch_capture: sku in candidate_skus) never
contain food. Patches the STAGED copy only (preimage == live f8c6b968...)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'decision_transport_launch.py'
ST = HERE / 'staged' / 'decision_transport_launch.py'
PRE = 'f8c6b96856a6b41108622eddc007bbc57f99948ced2b11745264d84909ed889e'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest() == PRE, 'live preimage changed'
(HERE / 'preserved_r6').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r6' / 'decision_transport_launch.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""MAX_CANDIDATES_PER_QUERY = 25      # more matches => query rejected as too broad (never truncated into a fake pick)
""", """MAX_CANDIDATES_PER_QUERY = 25      # more matches => query rejected as too broad (never truncated into a fake pick)
# ROLLING_SALE r7 (owner chat 2026-12-02 "비식품만 사"): owner buys only non-perishable catalog kind 'goods'.
OWNER_BUY_KINDS = frozenset({'goods'})


def owner_buyable(catalog):
    \"\"\"Owner policy filter (not a pick): catalog rows the owner allows the Market AI to choose from.\"\"\"
    return [c for c in catalog if isinstance(c, dict) and c.get('kind') in OWNER_BUY_KINDS]
"""),
("""            + 'Read the raw buyer posts. Completed purchases/reviews are NOT new demand; unmet need elsewhere is not a '
""", """            + 'OWNER POLICY: we buy ONLY non-perishable goods (catalog kind \"goods\": household, cleaning, kitchen, '
            'electric, bedding etc.). Food never appears in the catalog search, so search only for non-food needs.\\n'
            + 'Read the raw buyer posts. Completed purchases/reviews are NOT new demand; unmet need elsewhere is not a '
"""),
("""                found, rejected = search_catalog(catalog, queries or [])
""", """                found, rejected = search_catalog(owner_buyable(catalog), queries or [])
"""),
])
print('r7 staged:', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
