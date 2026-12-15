"""r5 renewer (owner chat 2026-12-02 "Yes, reprice"): writes renew_r5.py NEXT TO the live renew.py (swapped in at the
transition). Held SKUs (no non-held units) also get one sealed Market AI selection; selections are re-asked after 3 h so
an unsold listing gets re-priced. One model call per SKU per 3 h at most."""
import shutil
from pathlib import Path
from patchlib import patch

W = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
shutil.copyfile(W / 'renew.py', W / 'renew_r5.py')
patch(W / 'renew_r5.py', [
("RESELECT_AFTER_S = 12 * 3600 - 1800\n",
 "RESELECT_AFTER_S = 3 * 3600          # r5 (owner chat \"Yes, reprice\"): an unsold listing is re-priced every 3 h\n"),
("""    import rolling_select as rs
    held = rs.held_units(ROOT) or set()
    by = {}
    for u in inv['units']:
        if isinstance(u, dict) and u.get('unit') not in held and u.get('unit') not in exclude and u.get('grade') in ('A', 'B', 'C'):
            by.setdefault(u['sku'], []).append(u['unit'])
""", """    import rolling_select as rs
    held = rs.held_units(ROOT) or set()
    by = {}
    for u in inv['units']:
        if isinstance(u, dict) and u.get('unit') not in held and u.get('unit') not in exclude and u.get('grade') in ('A', 'B', 'C'):
            by.setdefault(u['sku'], []).append(u['unit'])
    sels, skipped = selections(rs, by, now, allow_rpc)
    return rl.stock_offers(ROOT, inv, sels, now, ss.STATE_DIR, ss.STOCK_KINDS['production'], names(), held)


def held_selections(inv, now, allow_rpc=True):
    \"\"\"r5: SKUs whose sellable units are ALL held -> one sealed held-mode Market AI selection per SKU (re-price).\"\"\"
    import rolling_select as rs
    held = rs.held_units(ROOT) or set()
    by, other = {}, set()
    for u in inv['units']:
        if not (isinstance(u, dict) and u.get('grade') in ('A', 'B', 'C')):
            continue
        if u.get('unit') in held:
            by.setdefault(u['sku'], []).append(u['unit'])
        else:
            other.add(u['sku'])
    by = {s: us for s, us in by.items() if s not in other}
    sels, _ = selections(rs, by, now, allow_rpc)
    return {s: v for s, v in sels.items() if v[0]['facts'].get('unit_mode') == 'held'}


def selections(rs, by, now, allow_rpc):
"""),
("""        sels[sku] = sel
    SEL_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')
    return rl.stock_offers(ROOT, inv, sels, now, ss.STATE_DIR, ss.STOCK_KINDS['production'], names(), held)
""", """        sels[sku] = sel
    SEL_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')
    return sels, skipped
"""),
("""    held, skipped = rl.held_offers(ROOT, inv, names(), now, ss.STATE_DIR, ss.HELD_KINDS['production'])
""", """    held, skipped = rl.held_offers(ROOT, inv, names(), now, ss.STATE_DIR, ss.HELD_KINDS['production'],
                                   selections=held_selections(inv, now, allow_rpc=allow_rpc))
"""),
])
print('renew_r5 written')
