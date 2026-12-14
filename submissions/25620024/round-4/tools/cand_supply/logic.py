import json
import time
from pathlib import Path

SKU = 'G08f8a849'
NOTICE = '새청무 5kg 견적 누락 — 기존 승인분 1개 확인'


def missing_quote(plan, hold, units, rows, window, now, got, spent, window_spent, cap):
    opened = float(window['opens_at'])
    if not window.get('open') or not 0 < opened <= now < float(window['closes_at']):
        return False
    if now >= float(plan['generated_at']) + float(plan['valid_seconds']):
        return False
    for row in rows:
        if row.get('type') != 'supply' or row.get('sku') != SKU or not opened <= float(row.get('ts', 0)) <= now:
            continue
        if 'credits' in row or str(row.get('skipped', '')).startswith('견적'):
            return False
    if got or spent >= float(plan['max_total_credits']):
        return False
    if spent + sum(float(unit['cost']) for unit in units) >= float(plan['max_stock_cost']):
        return False
    reserved = {str(row['unit']) for row in rows if row.get('type') == 'reservation' and float(row['reserved_until']) > now}
    owned = [unit for unit in units if unit.get('sku') == SKU]
    if any(str(unit['grade']).upper() in ('A', 'B') and float(unit['expires_at']) > now and str(unit['unit']) not in reserved for unit in owned):
        return False
    closeout = plan.get('closeout_max')
    if isinstance(closeout, dict) and int(closeout.get(SKU, 0)) < 1:
        return False
    return any(
        item.get('sku') == SKU and int(item['qty']) >= 1
        and (item.get('want') is None or int(item['want']) >= 1)
        and (SKU not in hold or item.get('no_hold'))
        and (not owned or item.get('top_up'))
        and float(item.get('max_unit_cost') or 0) > 0
        and (item.get('stock20') or window_spent < cap(plan, item))
        for item in plan.get('items', [])
    )


def summarize(result, plan, hold, inventory, window, got, spent, window_spent, cap):
    try:
        now = time.time()
        if not inventory or now >= float(window['closes_at']):
            return result
        current = inventory['restock']
        if float(current['opens_at']) != float(window['opens_at']):
            return result
        with open('data/book.jsonl', encoding='utf-8') as book:
            rows = [json.loads(line) for line in book if line.strip()]
        if missing_quote(plan, hold, inventory['units'], rows, current, time.time(), got.get(SKU, 0), spent, window_spent, cap):
            return {'summary': NOTICE, **result}
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        pass
    return result


ORIGINAL_END = " try:rlog('end',httpx.get(base+'/api/inventory',headers=h,timeout=20).json().get('restock',{}))\n except Exception:pass\n return {'ok':True,'spent':spent,'results':out}"
CANDIDATE_END = " end_inventory=None\n try:\n  response=httpx.get(base+'/api/inventory',headers=h,timeout=20)\n  snapshot=response.json()\n  rlog('end',snapshot.get('restock',{}))\n  if response.is_success:end_inventory=snapshot\n except Exception:pass\n return summarize({'ok':True,'spent':spent,'results':out},approved_plan,hold,end_inventory,rs,got,spent,wsp,win_cap)"
PLAN_START = " plan.setdefault('items',[])"


def patch_source(source):
    if source.count(ORIGINAL_END) != 1 or source.count(PLAN_START) != 1:
        return None
    return source.replace(ORIGINAL_END, CANDIDATE_END, 1).replace(PLAN_START, " approved_plan=dict(plan,items=list(plan.get('items',[])))\n" + PLAN_START, 1)


def run(args, kit):
    path = Path('tools/supply/logic.py')
    source = path.read_text(encoding='utf-8')
    patched = patch_source(source)
    scope = {'summarize': summarize}
    exec(compile(patched if patched is not None else source, str(path), 'exec'), scope)
    return scope['run'](args, kit)
