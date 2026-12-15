"""ROLLING_SALE round 47 (owner chat 2026-12-09 "상위권 사람들 분석" -> "방안 만들어" -> "생필품 매입(B)").
Auto-buy may also use the market sell-through summary of the PUBLIC ledger as demand evidence, honestly labelled:
 owner_batch.py               DEMAND_KINDS_OK += 'market_sellthrough' (past_settlement etc. stay refused).
 decision_transport_launch.py stage 1 explains the negative-id summary post; skeleton demand_kind is a choice of the two;
                              stage 2 states when each kind applies. Owner buy policy (goods + food shelf >= 720 h) unchanged.
 PARENT_NEXT_WINDOW_RUN.py    appends ONE summary post (D/market_sellthrough.py, sha-pinned here) after the 100 forum posts,
                              drops old summary posts from the saved snapshot, and refuses a decision whose demand_kind does
                              not match its source (market_sellthrough <=> negative id) -> clean no-quote.
 D/market_sellthrough.py      new file (staged/market_sellthrough.py).
SKU, quantity and resale price stay Market AI decisions; r34 exclusions, r40 stock cap 2 / last-cost cap, budget, cost floor
and every ledger guard unchanged. Preimages == live: owner_batch 99539c43899cab2b, decision_transport_launch f6a45a736a65a82c,
PARENT_NEXT_WINDOW_RUN 2f3bdf79271cd602."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
(HERE / 'preserved_r46').mkdir(exist_ok=True)
for n, pre in (('owner_batch.py', '99539c43899cab2b'), ('decision_transport_launch.py', 'f6a45a736a65a82c'),
               ('PARENT_NEXT_WINDOW_RUN.py', '2f3bdf79271cd602')):
    assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(D / n, HERE / 'preserved_r46' / n)
    shutil.copyfile(D / n, HERE / 'staged' / n)
MS_SHA = hashlib.sha256((HERE / 'staged' / 'market_sellthrough.py').read_bytes()).hexdigest()

patch(HERE / 'staged' / 'owner_batch.py', [
("""DEMAND_KINDS_OK = frozenset({'customer_request'})
""", """# r47 (owner chat 2026-12-09 "생필품 매입(B)"): the public-ledger market sell-through summary is owner-approved demand evidence
DEMAND_KINDS_OK = frozenset({'customer_request', 'market_sellthrough'})
"""),
])

patch(HERE / 'staged' / 'decision_transport_launch.py', [
("""OWNER_FOOD_MIN_SHELF_HOURS = 720
""", """OWNER_FOOD_MIN_SHELF_HOURS = 720
# r47 (owner chat 2026-12-09 "생필품 매입(B)"): market sell-through summary post (negative id) is owner-approved demand evidence
MARKET_SELLTHROUGH_NOTE = ('OWNER DEMAND AMENDMENT (owner chat "생필품 매입(B)"): a post with a NEGATIVE id is NOT a customer '
                           'post. It is the owner\\'s market sell-through summary, counted by code from the public market '
                           'ledger: items other shops actually sold most in the last 24 h, with their median sale price and '
                           'median wholesale unit cost (only items we may buy are listed). It IS owner-approved demand '
                           'evidence (demand_kind market_sellthrough), so you may search for its items as well.\\n')
MARKET_SELLTHROUGH_STAGE2 = ('\\n\\nOWNER DEMAND AMENDMENT: demand_kind is "market_sellthrough" exactly when demand_source_id is '
                             'the negative-id market sell-through summary, and "customer_request" for a real buyer post. The '
                             'median sale price in the summary is what customers actually paid other shops. Our shop sells '
                             'far slower than those shops, and stock pays storage every hour, so size the quantity for our '
                             'own sales, not theirs.')
"""),
("""            + 'Read the raw buyer posts. Completed""", """            + MARKET_SELLTHROUGH_NOTE + 'Read the raw buyer posts. Completed"""),
("""'demand_kind': sorted(ob.DEMAND_KINDS_OK)[0],""", """'demand_kind': '<' + ' | '.join(sorted(ob.DEMAND_KINDS_OK)) + '>',"""),
("""            + '\\n\\nFACTS:\\n' + facts""", """            + MARKET_SELLTHROUGH_STAGE2
            + '\\n\\nFACTS:\\n' + facts"""),
])

patch(HERE / 'staged' / 'PARENT_NEXT_WINDOW_RUN.py', [
("""SALE_ACTIVATION=HERE/'SALE_NATIVE_OPUS_20261201'/'service_state'/'SALE_SERVICE_ACTIVATION.json'
""", """SALE_ACTIVATION=HERE/'SALE_NATIVE_OPUS_20261201'/'service_state'/'SALE_SERVICE_ACTIVATION.json'
# r47 owner chat "생필품 매입(B)": public-ledger sell-through summary as one extra, honestly labelled demand post
SELLTHROUGH=HERE/'market_sellthrough.py'
SELLTHROUGH_SHA='%s'
def sellthrough_post(catalog):
 if sha(SELLTHROUGH)!=SELLTHROUGH_SHA:raise RuntimeError('sellthrough_source_pin_mismatch')
 import importlib.util as iu
 spec=iu.spec_from_file_location('market_sellthrough_r47',str(SELLTHROUGH));m=iu.module_from_spec(spec);spec.loader.exec_module(m)
 return m.window_post(catalog)
""" % MS_SHA),
(""" prior=buyer_rows(json.loads((transport.SNAP/'demand_observations.json').read_bytes()))
""", """ prior=[x for x in buyer_rows(json.loads((transport.SNAP/'demand_observations.json').read_bytes()))if x['id']>0]  # r47: drop old summaries
"""),
(""" posts=sorted({x['id']:x for x in prior+fresh}.values(),key=lambda x:x['id'],reverse=True)[:100]
""", """ posts=sorted({x['id']:x for x in prior+fresh}.values(),key=lambda x:x['id'],reverse=True)[:100]
 try:st_post=sellthrough_post(transport.owner_buyable(catalog));st_err=None
 except Exception as e:st_post,st_err=None,type(e).__name__+':'+str(e)[:160]
 (WORK/'R47_SELLTHROUGH.json').write_text(json.dumps({'at':time.time(),'post':st_post,'error':st_err},ensure_ascii=False),encoding='utf-8')
 if st_post:posts=posts+[st_post]
"""),
(""" d=json.loads(capture.decision_text(sealed['body']))
""", """ d=json.loads(capture.decision_text(sealed['body']))
 if(d.get('demand_kind')=='market_sellthrough')!=str(d.get('demand_source_id')).startswith('-'):  # r47 kind <=> source
  save({'state':'demand_kind_source_mismatch_no_quote','market_decision':d,'new_quotes':0,'new_payments':0});return
"""),
])
for n in ('owner_batch.py', 'decision_transport_launch.py', 'PARENT_NEXT_WINDOW_RUN.py', 'market_sellthrough.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
