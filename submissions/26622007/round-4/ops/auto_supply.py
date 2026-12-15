"""Deterministic zero-LLM supply-window, quoting, restock-shoutout & shop-card engine (12/06 hardened).

Rank-protection invariants:
- NEVER buys false-match asked items (blocks '세탁세제'->'입냄세제거 금연사탕', '소량 우유'->'24팩', '16팩'->'20입', 0-sale flops).
- NEVER underprices core staples: missing grades use forum_menu CORE_STEPS/CORE_A_STEPS (70%~95% list), never raw median.
- Protects cash balance & storage fees: at most 1 goods lot per window, at most 1 high-ticket appliance held shop-wide.
- Proven high-margin cash cows (refill & margin_picks) get first priority so bread-and-butter A/B stock never dries up.
- Only runs on pure timer wakes of the main loop (events == []); any A2A or human event still uses the LLM.
- Instant kill-switch: creating ops/auto_supply.off restores the original LLM main loop immediately.
"""
import json
import math
import os
import re
import time
from pathlib import Path

MAX_SKUS_PER_WINDOW = 3
MAX_GOODS_PER_WINDOW = 1
MAX_ATTEMPTS = 10
MIN_WINDOW_LEFT_S = 12
SUPPLY_COOLDOWN_S = 10.2      # server SUPPLY_GAP=10s + 0.2s safety margin
CARD_STALE_S = 600
LOW_MARGIN_NET = 250
ASK_MIN_NET = 400
ASK_MIN_SALES = 2
HIGH_GOODS_LIST = 80000
AB_REFILL_MIN_NET = 800
AB_REFILL_MIN_PAID_24H = 50
AB_REFILL_MIN_SHELF_H = 96
AB_REFILL_MAX_HELD = 10
MISSED_MIN_BY = 3
MISSED_MIN_NET = 1000         # 12/07 rank1: high-margin bar for speculative missed_demand
MISSED_MIN_SHELF_H = 168      # 12/07 rank1: >=168h shelf life only for missed_demand
MISSED_MIN_SALES = 10         # 12/07 rank1: >=10 cumulative market sales for missed_demand
INVENTORY_LEAN_UNITS = 55     # >55 units or >32 SKUs: enter lean mode (max 2 SKUs/window, no missed_demand expansion)
INVENTORY_HARD_UNITS = 85     # >85 units: enter diet mode (max 2 SKUs/window, core bundle + held==0 high-velocity food only)
INVENTORY_MAX_SKUS = 32       # target lean SKU breadth (matches top-rank shops 17-34 SKUs)
DIET_STAPLE_SOLD_24H = 6      # 12/07 cand1: ultra-fast profitable staple (e.g. 둥굴레차·취나물) refill velocity floor
DIET_STAPLE_PAID_24H = 50     # 12/07 cand1: ultra-fast profitable staple market 24h sales floor
DIET_STAPLE_ASK_SALES = 500   # 12/07 cand1: ultra-fast profitable staple cumulative market sales floor for verified asks
DIET_STAPLE_MIN_SHELF_H = 96  # >=96h shelf life required for thin-net (>0) ultra-fast staples
SHORT_ASK_MIN_SHELF_H = 24    # 12/09 15:10 cand3: 24<=sh<48 asked-only small buy (e.g. G5c96ee78 실큰두부 1팩)
SHORT_ASK_MIN_NET = 800
SHORT_ASK_MIN_SALES = 1000
SHORT_ASK_MAX_CAP = 2
C_OVER_BUNDLE_CAP_MIN = 10    # 12/09 15:10 cand1: stuck C units >= 10 caps refill/margin lot + fdelta at 2
POS1_STORAGE_ROTATE_CAP = 5000     # 12/07 18:10 cand2b: rotate pos1 when prior window's pos1 failed with storage > 5000
POS1_STORAGE_LOOKBACK_S = 7200     # 12/07 18:10 cand2b: look back at most 2h for prior window_done
POS1_ROTATE_TIERS = ('refill', 'margin', 'asked')
# 12/07 rank1: Core Top-11 food bundle specs {sku: (bundle_qty, held_ab_trigger)} for gas reduction & zero stockout
CORE_BUNDLE_SPECS = {
    'G0746760c': (6, 3),      # 동서 둥굴레차 50T (720h)
    'G78043c87': (4, 2),      # 단팥빵 90g×6 (48h)
    'G159be1f8': (6, 2),      # 취나물 (168h)
    'Gab7c8b3d': (4, 2),      # 계란 20구 (96h)
    'Gee21123c': (4, 1),      # 포기김치 2kg (168h)
    'G08f8a849': (6, 2),      # 새청무 쌀 5kg (720h)
    'G6e208aec': (4, 1),      # 삼겹살 500g (720h)
    'G00c60e91': (4, 1),      # 코나 커피 12입 (720h)
    'G00b8acf0': (4, 1),      # 생수 2L×6 (720h)
    'G02f9f99c': (4, 1),      # 총각김치 2kg (168h)
    'Ge0830546': (4, 1),      # 흰우유 200mL×24 (96h)
}
FAST_GOODS_SKUS = ('Ge7c7a1f6', 'G2d703bf8')   # 크리넥스 24롤, 유한젠 과탄산 표백제 2kg (fast consumables)
# B1 survey-fix 1208: food_candidates goods_fast_pick lane, held-unit targets (never buy at/over target)
FAST_GOODS_TARGETS = {'Ge7c7a1f6': 4, 'G2d703bf8': 2}
FAST_GOODS_MIN_PAID_24H = 20
ENDGAME_FILE = 'logs/endgame-mode.json'
ENDGAME_STAGES = ('off', 't36', 't24', 't6')
ENDGAME_TOP6_SKUS = ('G08f8a849', 'G0746760c', 'G78043c87', 'Gab7c8b3d', 'G159be1f8', 'Gee21123c')
OPEN_STATES = ('paying', 'unconfirmed')
RETRY_QTY_RE = re.compile(r'qty:\s*(\d+)')
OFF_FILE = 'ops/auto_supply.off'
LOG_REL = 'logs/auto-supply.jsonl'
PENDING_REL = 'logs/supply-pending.jsonl'
PC_REL = 'ops/price_ceiling_data.json'
CORE_FILE_REL = 'logs/core-price.json'
GRADE_ORDER = ('C', 'B', 'A')

# Mirrors ops/forum_menu.py CORE_PRICE_WORDS / CORE_STEPS / CORE_A_STEPS so auto_supply never underprices core staples!
CORE_PRICE_WORDS = ('쌀', '계란', '배추김치', '총각김치', '김치', '취나물',
                    '삼겹살', '그릭요거트', '우유', '두유', '칼국수', '크리넥스',
                    '단팥빵', '실큰두부', '두부', '콩나물')
CORE_STEPS = (0.70, 0.75, 0.80, 0.85, 0.90)
CORE_A_STEPS = (0.75, 0.80, 0.85, 0.90, 0.95)
CORE_SKU_CAPS = {
    'G08f8a849': (0.86, 0.82),
    'Gab7c8b3d': (0.78, 0.68),
    'G0746760c': (0.88, 0.78),
    'G78043c87': (0.88, 0.72),
    'G159be1f8': (0.84, 0.74),
    'Gee21123c': (0.80, 0.72),
    'G02f9f99c': (0.76, 0.66),
    'G6e208aec': (0.82, 0.74),
    'Ge7c7a1f6': (0.78, 0.72),
}

# Non-catalog / trap keywords that must NEVER be auto-bought from customer_asked_out_of_stock
ASK_TRAP_RE = re.compile(
    r'세탁세제|주방세제|세제|유연제|세탁용품|청소용품|치약|칫솔|사료|배변용품|강아지|세탁기|'
    r'키보드|스마트폰|휴대전화|필기구|메모지|문제집|농구공|배드민턴|셔틀콕|대파|크루아상|운동화|전구|바늘|비타민|영양제'
)
PACK_COUNT_RE = re.compile(r'(?<!\d)(\d+)\s*(?:팩|개입|입|병|캔|구|봉|롤|개)')
WEIGHT_RE = re.compile(r'(?<!\d)(\d+(?:\.\d+)?)\s*(kg|g|ml|l|리터)', re.I)
SECONDARY_MULT_RE = re.compile(
    r'(?:[x×X*]\s*(\d+)(?!\d)(?!\s*(?:팩|개입|입|병|캔|구|봉|롤|개))|(?<!\d)(\d+)\s*(?:박스|세트|판))'
)
_THOUSANDS_RE = re.compile(r'(?<=\d),(?=\d{3}(?!\d))')


def is_disabled(shop_dir):
    return (Path(shop_dir) / OFF_FILE).exists()


def load_endgame_stage(shop_dir):
    """Read optional operator flag logs/endgame-mode.json (zero hardcoded end timestamp; absent = 'off')."""
    try:
        with open(Path(shop_dir) / ENDGAME_FILE, encoding='utf-8') as f:
            data = json.load(f)
        st = str(data.get('stage') or '').strip().lower() if isinstance(data, dict) else 'off'
        return st if st in ENDGAME_STAGES else 'off'
    except (OSError, ValueError, TypeError):
        return 'off'


def _parse_429_wait(res):
    raw = (res.get('response') or {}).get('wait') if isinstance(res.get('response'), dict) else 2.0
    if isinstance(raw, bool):
        wf = 2.0
    else:
        try:
            wf = float(raw)
            if not math.isfinite(wf):
                wf = 2.0
        except (TypeError, ValueError):
            wf = 2.0
    return wf, min(12.3, max(0.5, wf + 0.3))


def _hit_supply_api(res):
    """True when buy_food_lot reached /api/supply and created a server-side quote (triggers 10s SUPPLY_GAP)."""
    if not isinstance(res, dict):
        return False
    if res.get('ok') or res.get('quoted_at') is not None:
        return True
    if any(k in res for k in ('quote', 'goods', 'max_goods', 'total', 'retry', 'paid_unconfirmed')):
        return True
    err = str(res.get('error') or '').lower()
    return 'exceeds break-even' in err or err.startswith('quote ')


def _next_cooldown(res, call_start, call_end, cur_cooldown):
    """Return updated monotonic/epoch cooldown deadline after a buy_food_lot call."""
    if not isinstance(res, dict):
        return cur_cooldown
    if res.get('status') == 429:
        _, sleep_dur = _parse_429_wait(res)
        return max(cur_cooldown, call_end + sleep_dur)
    if not _hit_supply_api(res):
        return cur_cooldown
    base_ts = call_end
    raw_qa = res.get('quoted_at')
    if isinstance(raw_qa, (int, float)) and not isinstance(raw_qa, bool) and math.isfinite(raw_qa):
        if call_start - 2.0 <= raw_qa <= call_end + 1.0:
            base_ts = min(call_end, float(raw_qa))
    return max(cur_cooldown, base_ts + SUPPLY_COOLDOWN_S)


def _attach_dues(entry, res):
    if not isinstance(res, dict):
        return entry
    st_v = res.get('storage')
    if isinstance(st_v, (int, float)) and not isinstance(st_v, bool) and math.isfinite(st_v) and st_v > 0:
        entry['storage'] = int(st_v)
    ff_v = res.get('forum_fees')
    if isinstance(ff_v, (int, float)) and not isinstance(ff_v, bool) and math.isfinite(ff_v) and ff_v > 0:
        entry['forum_fees'] = int(ff_v)
    return entry


def _unwrap(out):
    if isinstance(out, dict) and out.get('ok') and isinstance(out.get('result'), dict):
        return out['result']
    return None


def _log_jsonl(shop_dir, row):
    try:
        p = Path(shop_dir) / LOG_REL
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
    except OSError:
        pass


def _open_pending(shop_dir):
    p = Path(shop_dir) / PENDING_REL
    latest = {}
    try:
        for line in p.read_text(encoding='utf-8', errors='replace').splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get('quote') is not None:
                q = str(r['quote'])
                latest[q] = dict(latest.get(q, {}), **r)
    except OSError:
        return {}
    return {q: r for q, r in latest.items() if r.get('state') in OPEN_STATES}


def _load_pc_items(shop_dir):
    try:
        d = json.loads((Path(shop_dir) / PC_REL).read_text(encoding='utf-8'))
        return d.get('items') if isinstance(d, dict) and isinstance(d.get('items'), dict) else {}
    except (OSError, ValueError):
        return {}


def _load_core_state(shop_dir):
    try:
        d = json.loads((Path(shop_dir) / CORE_FILE_REL).read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _pc_net(pc_items, sku):
    it = pc_items.get(sku)
    if isinstance(it, list) and len(it) >= 7:
        ms, mc = it[5], it[6]
        if isinstance(ms, (int, float)) and isinstance(mc, (int, float)) and not isinstance(ms, bool) and not isinstance(mc, bool):
            if math.isfinite(ms) and math.isfinite(mc) and ms > 0 and mc > 0:
                return int(ms * 0.99 - mc - 415)
    return None


def _finite_num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _pos_int(v):
    if isinstance(v, int) and not isinstance(v, bool) and v > 0:
        return v
    return 0


def _held_count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _row_c_over(row):
    if not isinstance(row, dict):
        return 0
    held_all = _held_count(row.get('held'))
    if held_all is None:
        return 0
    held_ab = _held_count(row.get('held_ab')) if 'held_ab' in row else held_all
    if held_ab is None:
        return 0
    return max(0, held_all - held_ab)


def _nonneg_int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _forum_delta_entry(forum_deltas, sku):
    """Return validated (unmet, demand) tuple for `sku` from `forum_deltas`, or None if missing/malformed."""
    if not isinstance(forum_deltas, dict):
        return None
    entry = forum_deltas.get(sku)
    if not isinstance(entry, dict):
        return None
    unmet = _nonneg_int(entry.get('unmet'))
    demand = _nonneg_int(entry.get('demand'))
    if unmet is None:
        return None
    if demand is None:
        demand = unmet
    return unmet, demand


def _pc_sales(pc_items, sku):
    it = pc_items.get(sku) if isinstance(pc_items, dict) else None
    if isinstance(it, list) and len(it) > 7:
        v = _finite_num(it[7])
        if v is not None and v >= 0:
            return int(v)
    return 0


def _pc_shelf(pc_items, sku):
    it = pc_items.get(sku) if isinstance(pc_items, dict) else None
    if isinstance(it, list) and len(it) > 3:
        v = _finite_num(it[3])
        if v is not None and v > 0:
            return v
    return None


def _last_pos1_storage_sku(shop_dir, now, max_bytes=65536):
    """Return SKU of the most recent window_done's tried[0] if it failed with storage > POS1_STORAGE_ROTATE_CAP
    within POS1_STORAGE_LOOKBACK_S (2h); None otherwise."""
    p = Path(shop_dir) / LOG_REL
    try:
        with open(p, 'rb') as f:
            f.seek(0, 2)
            size = f.tell()
            start = max(0, size - max_bytes)
            f.seek(start)
            if start > 0:
                f.readline()
            lines = f.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict) or r.get('event') != 'window_done':
            continue
        ts = _finite_num(r.get('ts'))
        if ts is None or not (0.0 <= now - ts <= POS1_STORAGE_LOOKBACK_S):
            return None
        tried = r.get('tried')
        if not isinstance(tried, list) or not tried or not isinstance(tried[0], dict):
            return None
        first = tried[0]
        st = _finite_num(first.get('storage'))
        sku = first.get('sku')
        if first.get('ok') is False and st is not None and st > POS1_STORAGE_ROTATE_CAP and isinstance(sku, str) and sku:
            return sku
        return None
    return None


def _rotate_pos1_starved(plan, last_pos1_storage_sku):
    """Fair round-robin anti-starvation swap strictly between peer top-tier (refill/margin/asked) SKUs
    when plan[0] was refused on storage > POS1_STORAGE_ROTATE_CAP in the immediately preceding window."""
    if (not isinstance(last_pos1_storage_sku, str) or not last_pos1_storage_sku
            or not isinstance(plan, list) or len(plan) < 2):
        return plan, None
    if (plan[0][0] == last_pos1_storage_sku
            and plan[0][2] in POS1_ROTATE_TIERS
            and plan[1][2] in POS1_ROTATE_TIERS):
        rotated = [plan[1], plan[0]] + plan[2:]
        return rotated, {'from': plan[0][0], 'to': plan[1][0]}
    return plan, None


def _row_shelf(row, pc_items, sku):
    if isinstance(row, dict):
        for k in ('shelf_h', 'shelf_hours'):
            v = _finite_num(row.get(k))
            if v is not None and v > 0:
                return v
    return _pc_shelf(pc_items, sku)


def _is_food_sku(pc_items, sku, row=None):
    """Fail-closed food-only verification: requires explicit 'food' in pc_items (and row['kind'] if present)."""
    if isinstance(row, dict) and row.get('kind') is not None and row.get('kind') != 'food':
        return False
    pc_row = pc_items.get(sku) if isinstance(pc_items, dict) else None
    return isinstance(pc_row, list) and len(pc_row) > 1 and pc_row[1] == 'food'


def _bad_history(ours_7d, net=None, shelf_h=None):
    """12/07 rank1: True when 7d [bought, sold, expired] indicates expiry bleed or 0-sale flop."""
    if not isinstance(ours_7d, (list, tuple)) or len(ours_7d) < 3:
        return False
    bought = _finite_num(ours_7d[0]) or 0.0
    sold = _finite_num(ours_7d[1]) or 0.0
    exp = _finite_num(ours_7d[2]) or 0.0
    if bought >= 2 and sold <= 0:
        return True
    if exp >= 1 and sold <= 0:
        return True
    if exp >= 2 and exp * 5 >= (sold + exp):
        return True
    sh_f = _finite_num(shelf_h)
    if sh_f is not None and sh_f <= 48 and exp >= 2 and sold < 10:
        return True
    net_f = _finite_num(net)
    if net_f is not None and net_f < LOW_MARGIN_NET and exp >= 2:
        return True
    return False


def _is_fast_goods_pick(gp):
    if not isinstance(gp, dict):
        return False
    sku = gp.get('sku')
    if sku in FAST_GOODS_SKUS:
        return True
    p24 = _finite_num(gp.get('paid_24h'))
    return p24 is not None and p24 >= FAST_GOODS_MIN_PAID_24H


def _fast_lane_rows(fc):
    """B1: [(sku, qty)] from food_candidates goods_fast_pick (list, or one dict), FAST_GOODS_TARGETS SKUs only, qty capped
    at 3 and at target - held. over_cost rows are still tried: buy_food_lot's break-even (12 h storage, 3% warranty)
    refuses a quote over it. Not blocked by slow goods held (that block is for slow high-value goods only)."""
    raw = fc.get('goods_fast_pick') if isinstance(fc, dict) else None
    rows = [raw] if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    out = []
    for gp in rows:
        if not isinstance(gp, dict):
            continue
        sku = gp.get('sku')
        target = FAST_GOODS_TARGETS.get(sku) if isinstance(sku, str) else None
        if target is None:
            continue
        held = _held_count(gp.get('held'))
        q = min(3, _pos_int(gp.get('qty')), target - (held or 0))
        if q > 0:
            out.append((sku, q))
    return out


def _has_slow_goods_held(fc):
    if not isinstance(fc, dict):
        return False
    for g in (fc.get('goods_held') or []):
        sku = g.get('sku') if isinstance(g, dict) else (g if isinstance(g, str) else None)
        if sku and sku not in FAST_GOODS_SKUS:
            return True
    return False


def _card_stale(shop_dir, now):
    p = Path(shop_dir) / 'card.json'
    try:
        return (now - p.stat().st_mtime) > CARD_STALE_S
    except OSError:
        return True


def _norm_num_text(s):
    return _THOUSANDS_RE.sub('', str(s or ''))


def _is_small_option(opt_name, opt_pack, max_count=4):
    """True only when a catalog option is genuinely small (<= 1000g/ml total or <= max_count pieces)."""
    n_name = _norm_num_text(opt_name)
    n_pack = _norm_num_text(opt_pack).strip()
    txt = n_name if (n_pack and n_pack in n_name) else f"{n_name} {n_pack}"
    counts = [int(m.group(1)) for m in PACK_COUNT_RE.finditer(txt)]
    if any(c <= 0 for c in counts):
        return False
    extra_mults = [int(m.group(1) or m.group(2)) for m in SECONDARY_MULT_RE.finditer(txt)]
    if any(m <= 0 for m in extra_mults):
        return False
    base_count = max(counts) if counts else 1
    total_mult = base_count * (math.prod(extra_mults) if extra_mults else 1)
    if (counts or extra_mults) and total_mult > max_count:
        return False
    w_matches = list(WEIGHT_RE.finditer(txt))
    if w_matches:
        bases = [
            float(m.group(1)) * (1000.0 if m.group(2).lower() in ('kg', 'l', '리터') else 1.0)
            for m in w_matches
        ]
        if any(b <= 0.0 or not math.isfinite(b) for b in bases):
            return False
        return max(bases) * total_mult <= 1000.0
    return bool(counts) and total_mult <= max_count


def _is_single_pack_short_option(opt_name, opt_pack):
    """True only when a <48h food SKU is a single small pack (blocks 4-pack/8-pack multi-packs & >1kg/L)."""
    n_name = _norm_num_text(opt_name)
    n_pack = _norm_num_text(opt_pack).strip()
    txt = n_name if (n_pack and n_pack in n_name) else f"{n_name} {n_pack}"
    counts = [int(m.group(1)) for m in PACK_COUNT_RE.finditer(txt)]
    if any(c <= 0 for c in counts):
        return False
    extra_mults = [int(m.group(1) or m.group(2)) for m in SECONDARY_MULT_RE.finditer(txt)]
    if any(m <= 0 for m in extra_mults):
        return False
    base_count = max(counts) if counts else 1
    total_mult = base_count * (math.prod(extra_mults) if extra_mults else 1)
    if total_mult > 1:
        return False
    w_matches = list(WEIGHT_RE.finditer(txt))
    if w_matches:
        bases = [
            float(m.group(1)) * (1000.0 if m.group(2).lower() in ('kg', 'l', '리터') else 1.0)
            for m in w_matches
        ]
        if any(b <= 0.0 or not math.isfinite(b) for b in bases):
            return False
        return max(bases) * total_mult <= 1000.0
    return True


def _short_ask_net(pc_items, sku):
    """Expected unit net profit for 24<=sh<48 asked staples: uses core A/B quote midpoint when raw 24h median is
    pulled down by C-grade clearance dumps (only when ms > mc > 0 in pc_items), else _pc_net."""
    base_net = _pc_net(pc_items, sku)
    it = pc_items.get(sku) if isinstance(pc_items, dict) else None
    if not (isinstance(it, list) and len(it) >= 7):
        return base_net
    name, lp, ms, mc = it[0], it[2], it[5], it[6]
    if not (isinstance(ms, (int, float)) and isinstance(mc, (int, float)) and not isinstance(ms, bool) and not isinstance(mc, bool)):
        return base_net
    if not (math.isfinite(ms) and math.isfinite(mc) and ms > 0 and mc > 0 and ms > mc):
        return base_net
    ca = _core_target(sku, name, lp, 'A', {})
    cb = _core_target(sku, name, lp, 'B', {})
    if ca is not None and cb is not None:
        core_net = int(((ca + cb) / 2.0) * 0.99 - mc - 415)
        return max(base_net, core_net) if base_net is not None else core_net
    return base_net


def _short_shelf_ask_ok(pc_items, sku, sh=None, opt=None, ours_7d=None):
    """Allow 24<=sh<48 food strictly on customer_asked_out_of_stock when single-pack, net>=800, sales>=1000, not _bad_history."""
    if not _is_food_sku(pc_items, sku, opt):
        return False
    pc_sh = _pc_shelf(pc_items, sku)
    row_sh = _row_shelf(opt, pc_items, sku) if sh is None else sh
    vals = [v for v in (pc_sh, row_sh) if v is not None]
    if not vals or min(vals) < SHORT_ASK_MIN_SHELF_H or max(vals) >= 48:
        return False
    eff_sh = min(vals)
    if isinstance(opt, dict) and opt.get('multi_pack'):
        return False
    pc_row = pc_items.get(sku) if isinstance(pc_items, dict) else None
    pc_name = pc_row[0] if isinstance(pc_row, list) and pc_row else ''
    opt_name = opt.get('name') if isinstance(opt, dict) else ''
    opt_pack = opt.get('pack') if isinstance(opt, dict) else ''
    if not _is_single_pack_short_option(f"{pc_name} {opt_name}", opt_pack):
        return False
    s_net = _short_ask_net(pc_items, sku)
    if s_net is None or s_net < SHORT_ASK_MIN_NET:
        return False
    if _pc_sales(pc_items, sku) < SHORT_ASK_MIN_SALES:
        return False
    h7 = ours_7d if ours_7d is not None else (opt.get('ours_7d') if isinstance(opt, dict) else None)
    if _bad_history(h7, s_net, eff_sh):
        return False
    return True


def _ask_matches_option(ask_entry, opt, pc_items, ours_7d=None):
    """Strict semantic, size, small-pack & profitability gate on customer_asked_out_of_stock auto-buys."""
    asked_list = ask_entry.get('asked') if isinstance(ask_entry.get('asked'), list) else []
    asked_str = ' '.join(str(x) for x in asked_list)
    if ASK_TRAP_RE.search(asked_str):
        return False
    if opt.get('we_hold') or opt.get('near') or opt.get('multi_pack') or opt.get('not_wanted') or opt.get('spec_miss'):
        return False
    sku = opt.get('sku')
    if not isinstance(sku, str) or not sku:
        return False
    opt_name = str(opt.get('name') or '')
    # Explicit count fidelity: e.g. '16팩' asked must not buy '20입'
    norm_asked = _norm_num_text(asked_str)
    norm_opt = _norm_num_text(f"{opt_name} {opt.get('pack') or ''}")
    asked_counts = {int(m.group(1)) for m in PACK_COUNT_RE.finditer(norm_asked) if int(m.group(1)) >= 4}
    opt_counts = {int(m.group(1)) for m in PACK_COUNT_RE.finditer(norm_opt)}
    if asked_counts and opt_counts and not (asked_counts & opt_counts):
        return False
    # Small-pack fidelity: never buy 24-pack milk or 20-pack soymilk for a small-pack ask!
    # Explicit small-pack count match (e.g. '단팥빵 90g 6개입', total <= 1000g/ml, <= 6 pieces, not multi_pack) is allowed.
    if ask_entry.get('small_pack_asked'):
        explicit_small_ok = bool(
            asked_counts and (asked_counts & opt_counts)
            and not opt.get('multi_pack')
            and _is_small_option(opt_name, opt.get('pack'), max_count=6)
        )
        if not explicit_small_ok and not _is_small_option(opt_name, opt.get('pack')):
            return False
    # Word-boundary check: at least one >=2-char Korean token from `asked` must match as whole/suffix word in opt_name
    # (prevents '세제' matching '입냄세제거', '콜라' matching '쇼콜라'!)
    ask_toks = [w for w in re.findall(r'[가-힣]{2,}', asked_str)
                if w not in ('소량', '소포장', '포장', '작은', '낱개', '일반', '보통', '냉장', '냉동', '상온', '국내산', '국산', '찌개용', '구이용', '또는')]
    opt_words = re.findall(r'[가-힣]+', re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', opt_name))
    if ask_toks:
        if opt_words and not any(w == t or w.endswith(t) for t in ask_toks for w in opt_words):
            return False
    else:
        single_kr = [w for w in re.findall(r'(?<![가-힣])[가-힣](?![가-힣])', asked_str)
                     if w not in ('것', '거', '수', '개', '봉', '팩', '병', '캔', '입', '구', '판', '통', '포', '대', '장', '매', '롤', '잔')]
        ascii_toks = [w.lower() for w in re.findall(r'[A-Za-z]{2,}', asked_str)
                      if w.lower() not in ('kg', 'mg', 'ml', 'cc', 'ea', 'oz', 'lb', 'pack')]
        kr_ok = bool(single_kr and opt_words and any(w == t or w.endswith(t) for t in single_kr for w in opt_words))
        as_ok = bool(ascii_toks and any(t in opt_name.lower() for t in ascii_toks))
        if not (kr_ok or as_ok):
            return False
    # Food-only & market liquidity/profitability gate (never auto-buy non-food, 0-sale flops or bleeding SKUs!)
    if not _is_food_sku(pc_items, sku, opt):
        return False
    sh = _row_shelf(opt, pc_items, sku)
    pc_sh = _pc_shelf(pc_items, sku)
    eff_sh = min(sh, pc_sh) if (sh is not None and pc_sh is not None) else (sh if sh is not None else pc_sh)
    if eff_sh is not None and eff_sh < 48:
        return _short_shelf_ask_ok(pc_items, sku, sh=eff_sh, opt=opt, ours_7d=ours_7d)
    net = _pc_net(pc_items, sku)
    h7 = opt.get('ours_7d') if opt.get('ours_7d') is not None else ours_7d
    if _bad_history(h7, net):
        return False
    sales = _pc_sales(pc_items, sku)
    staple_ok = (net is not None and net > 0
                 and sales >= DIET_STAPLE_ASK_SALES
                 and sh is not None and sh >= DIET_STAPLE_MIN_SHELF_H)
    if net is None or (not staple_ok and (net < ASK_MIN_NET or sales < ASK_MIN_SALES)):
        return False
    return True


def _margin_pick_qty(m, pc_items):
    """Effective refill qty for a margin_picks entry.
    Fails closed on high_expiry / over_cost. If qty > 0, returns qty. Otherwise, unblocks A/B refill for top
    high-margin, high-velocity, long-shelf cash cows (e.g. 새청무 쌀 5kg) when stuck C-grade units zeroed qty
    despite held_ab < min(cover, 4) and total held < AB_REFILL_MAX_HELD (capped by remaining headroom)."""
    if not isinstance(m, dict) or not m.get('sku'):
        return 0
    if m.get('high_expiry') or m.get('over_cost'):
        return 0
    raw_q = m.get('qty')
    q = raw_q if isinstance(raw_q, int) and not isinstance(raw_q, bool) else 0
    if q > 0:
        return q
    sku = m['sku']
    net = m.get('net')
    paid_24h = m.get('paid_24h')
    held_ab = m.get('held_ab')
    held = m.get('held')
    cover = m.get('cover')
    if not (isinstance(net, (int, float)) and not isinstance(net, bool) and math.isfinite(net) and net >= AB_REFILL_MIN_NET):
        return 0
    if not (isinstance(paid_24h, (int, float)) and not isinstance(paid_24h, bool) and math.isfinite(paid_24h) and paid_24h >= AB_REFILL_MIN_PAID_24H):
        return 0
    if not (isinstance(held_ab, int) and not isinstance(held_ab, bool) and held_ab >= 0):
        return 0
    if not (isinstance(held, int) and not isinstance(held, bool) and 0 <= held < AB_REFILL_MAX_HELD):
        return 0
    if not (isinstance(cover, int) and not isinstance(cover, bool) and cover > 0):
        return 0
    raw_sh = m.get('shelf_h')
    sh = float(raw_sh) if isinstance(raw_sh, (int, float)) and not isinstance(raw_sh, bool) and math.isfinite(raw_sh) else _pc_shelf(pc_items, sku)
    if sh is None or not math.isfinite(sh) or sh < AB_REFILL_MIN_SHELF_H:
        return 0
    want_ab = min(4, cover)
    if held_ab < want_ab:
        return min(4, want_ab - held_ab, AB_REFILL_MAX_HELD - held)
    return 0


def inventory_mode(fc):
    """Shop-wide working-capital thermostat ('normal' | 'lean' | 'diet') from food_candidates held_units/held_skus."""
    if not isinstance(fc, dict):
        return 'normal'
    hu = fc.get('held_units')
    hs = fc.get('held_skus')
    units = hu if isinstance(hu, int) and not isinstance(hu, bool) and hu >= 0 else 0
    skus = hs if isinstance(hs, int) and not isinstance(hs, bool) and hs >= 0 else 0
    if units > INVENTORY_HARD_UNITS:
        return 'diet'
    if units > INVENTORY_LEAN_UNITS or skus > INVENTORY_MAX_SKUS:
        return 'lean'
    return 'normal'


def _normalize_ours_7d(entry):
    """Normalize ours_7d from either [bought, sold, expired] or {'bought', 'sold', 'expired'}."""
    if isinstance(entry, (list, tuple)) and len(entry) >= 3:
        return entry
    if isinstance(entry, dict):
        return [entry.get('bought', 0), entry.get('sold', 0), entry.get('expired', 0)]
    return None


def _collect_known_held(fc, mp, held_skus):
    """Union verified `held_skus` with any SKU reported held > 0 in fc/mp. Returns None if held_skus is None/invalid."""
    if held_skus is None or isinstance(held_skus, (str, bytes, dict)):
        return None
    out = set()
    try:
        for s in held_skus:
            if isinstance(s, str) and s:
                out.add(s)
    except TypeError:
        return None
    if isinstance(fc, dict):
        for r in (fc.get('refill') or []):
            if isinstance(r, dict) and isinstance(r.get('sku'), str) and r['sku'] and (_held_count(r.get('held')) or 0) > 0:
                out.add(r['sku'])
        for g in (fc.get('goods_held') or []):
            if isinstance(g, dict) and isinstance(g.get('sku'), str) and g['sku']:
                out.add(g['sku'])
        for e in (fc.get('customer_asked_out_of_stock') or []):
            if isinstance(e, dict):
                for o in (e.get('buy_options') or []):
                    if isinstance(o, dict) and o.get('we_hold') and isinstance(o.get('sku'), str) and o['sku']:
                        out.add(o['sku'])
    if isinstance(mp, dict):
        for m in (mp.get('margin_picks') or []):
            if isinstance(m, dict) and isinstance(m.get('sku'), str) and m['sku'] and (_held_count(m.get('held')) or 0) > 0:
                out.add(m['sku'])
    return out


def _collect_ours_7d(fc, mp, ours_7d_map):
    """Collect {sku: [bought, sold, expired]} from explicit map plus fc/mp entries."""
    out = {}
    if isinstance(ours_7d_map, dict):
        for sku, v in ours_7d_map.items():
            if isinstance(sku, str) and sku:
                norm = _normalize_ours_7d(v)
                if norm is not None:
                    out[sku] = norm
    if isinstance(fc, dict):
        for r in (fc.get('refill') or []):
            if isinstance(r, dict) and isinstance(r.get('sku'), str) and r['sku'] and r['sku'] not in out:
                norm = _normalize_ours_7d(r.get('ours_7d'))
                if norm is not None:
                    out[r['sku']] = norm
        for e in (fc.get('customer_asked_out_of_stock') or []):
            if isinstance(e, dict):
                for o in (e.get('buy_options') or []):
                    if isinstance(o, dict) and isinstance(o.get('sku'), str) and o['sku'] and o['sku'] not in out:
                        norm = _normalize_ours_7d(o.get('ours_7d'))
                        if norm is not None:
                            out[o['sku']] = norm
    if isinstance(mp, dict):
        for m in (mp.get('margin_picks') or []):
            if isinstance(m, dict) and isinstance(m.get('sku'), str) and m['sku'] and m['sku'] not in out:
                norm = _normalize_ours_7d(m.get('ours_7d'))
                if norm is not None:
                    out[m['sku']] = norm
    return out


def _fetch_held_skus(tb, market, now, held_skus_fn=None):
    """Return verified set of currently held SKUs (free + held/reserved), or None (fail-closed) if truncated/unavailable."""
    if callable(held_skus_fn):
        try:
            res = held_skus_fn()
            if res is None or isinstance(res, (str, bytes, dict)):
                return None
            return {s for s in res if isinstance(s, str) and s}
        except Exception:
            return None
    tools = getattr(tb, 'tools', None)
    if isinstance(tools, dict) and 'check_item_inventory' in tools:
        inv_res = _unwrap(tb.call('check_item_inventory', {}))
        if (isinstance(inv_res, dict) and inv_res.get('ok') is not False
                and isinstance(inv_res.get('skus'), list) and not inv_res.get('more_skus')):
            hu = inv_res.get('held_units')
            held_rows = inv_res.get('held')
            held_ok = True
            if isinstance(hu, int) and not isinstance(hu, bool) and hu > 0:
                if not isinstance(held_rows, list):
                    held_ok = False
                else:
                    listed_n = sum(
                        r.get('n', 0) for r in held_rows
                        if (isinstance(r, dict) and isinstance(r.get('sku'), str) and r['sku']
                            and isinstance(r.get('n'), int) and not isinstance(r.get('n'), bool) and r.get('n', 0) > 0)
                    )
                    if listed_n < hu:
                        held_ok = False
            if held_ok:
                skus = {r['sku'] for r in inv_res['skus'] if isinstance(r, dict) and isinstance(r.get('sku'), str) and r['sku']}
                for r in (held_rows or []):
                    if isinstance(r, dict) and isinstance(r.get('sku'), str) and r['sku']:
                        skus.add(r['sku'])
                return skus
    ctx = getattr(tb, 'ctx', None)
    tok = (ctx.get('tokens') or {}).get('shop') if isinstance(ctx, dict) and isinstance(ctx.get('tokens'), dict) else None
    if isinstance(tok, str) and tok.strip() and isinstance(market, str) and market.strip():
        try:
            import httpx
            r = httpx.get(
                market.rstrip('/') + '/api/inventory',
                headers={'Authorization': f'Bearer {tok.strip()}'},
                timeout=4.0,
            )
            if r.status_code == 200:
                data = r.json()
                units = data.get('units') if isinstance(data, dict) else None
                if isinstance(units, list):
                    skus = set()
                    for u in units:
                        if not isinstance(u, dict):
                            continue
                        sku = u.get('sku')
                        if not isinstance(sku, str) or not sku:
                            continue
                        exp = u.get('expires_at')
                        if isinstance(exp, (int, float)) and not isinstance(exp, bool) and math.isfinite(exp) and 0 < exp <= now:
                            continue
                        skus.add(sku)
                    return skus
        except Exception:
            pass
    return None


def build_buy_plan(fc, mp, due, pc_items, forum_deltas=None, held_skus=None, ours_7d_map=None, endgame_stage='off'):
    """Construct deduplicated, rank-safe purchase priority queue [(sku, qty, tier, reason)].

    12/07 rank1 improvements:
      - Core Top-11 food staples bundle-buy (qty=4~6) proactively at held_ab <= trigger across all modes to cut fixed gas
        fees and eliminate stockout loss, while non-core speculative bloat (diet_fdelta) is disabled.
      - Non-food goods limited strictly to verified fast-turnover consumables (paid_24h>=20 / 크리넥스) when no slow
        storage-bleeding goods remain held.
      - Optional operator endgame_stage ('off'|'t36'|'t24'|'t6' from logs/endgame-mode.json; zero hardcoded end time).
    """
    if endgame_stage == 't6':
        return []
    mode = inventory_mode(fc)
    qty_cap = 2 if mode == 'diet' else (3 if mode == 'lean' else 4)
    plan, seen = [], set()
    any_held_skus = _collect_known_held(fc, mp, held_skus if held_skus is not None else ()) or set()
    ours_map = _collect_ours_7d(fc, mp, ours_7d_map)

    def _eff_cap(sku, tier, sh):
        if endgame_stage == 't24':
            return 2
        if endgame_stage == 't36':
            return 3
        if sku in CORE_BUNDLE_SPECS and tier in ('refill', 'margin', 'asked'):
            spec_q = CORE_BUNDLE_SPECS[sku][0]
            if sh is not None and sh < 168:
                return min(4, spec_q)
            return spec_q
        if tier == 'goods':
            return 3
        if mode == 'normal' and tier in ('refill', 'margin') and sh is not None and sh >= 168:
            return 6
        return qty_cap

    def add(sku, qty, tier, reason, max_cap=None):
        if not isinstance(sku, str) or not sku or sku in seen:
            return
        q = _pos_int(qty)
        if q < 1:
            return
        sh = _pc_shelf(pc_items, sku)
        if tier in ('refill', 'margin', 'missed', 'due') and sh is not None and sh < 48:
            return
        if tier == 'asked' and sh is not None and sh < 48:
            if sku in any_held_skus or not _short_shelf_ask_ok(pc_items, sku, sh=sh, ours_7d=ours_map.get(sku)):
                return
        if endgame_stage == 't36' and (tier == 'goods' or (sh is not None and sh < 96)):
            return
        pc_row = pc_items.get(sku) if isinstance(pc_items, dict) else None
        if tier == 'missed' and isinstance(pc_row, list) and len(pc_row) > 1 and pc_row[1] != 'food':
            return
        cap = _eff_cap(sku, tier, sh)
        if tier == 'asked' and sh is not None and sh < 48:
            cap = min(cap, SHORT_ASK_MAX_CAP)
        if max_cap is not None:
            cap = min(cap, max_cap)
        final_q = min(cap, q)
        if tier in ('refill', 'margin', 'asked', 'due') and _is_food_sku(pc_items, sku):
            fd_entry = _forum_delta_entry(forum_deltas, sku)
            if fd_entry is not None:
                unmet, demand = fd_entry
                if unmet > 0:
                    boosted = min(cap, final_q + unmet)
                    added_q = boosted - final_q
                    if added_q > 0:
                        final_q = boosted
                        reason = f"{reason}+fdelta(+{added_q}:{unmet}/{demand})"
        seen.add(sku)
        plan.append((sku, final_q, tier, reason))

    refills = [r for r in ((fc.get('refill') or []) if isinstance(fc, dict) else [])
               if isinstance(r, dict) and r.get('sku') and not r.get('high_expiry')
               and _pos_int(r.get('qty')) > 0
               and not _bad_history(r.get('ours_7d'), r.get('net'), _row_shelf(r, pc_items, r['sku']))]
    margins = []
    for m in ((mp.get('margin_picks') or []) if isinstance(mp, dict) else []):
        mq = _margin_pick_qty(m, pc_items)
        if mq > 0 and not _bad_history(m.get('ours_7d'), m.get('net'), _row_shelf(m, pc_items, m['sku'])):
            margins.append((m, mq))

    if endgame_stage == 't24':
        for r in refills:
            sku = r['sku']
            if sku in ENDGAME_TOP6_SKUS and _held_count(r.get('held')) == 0 and _is_food_sku(pc_items, sku, r):
                add(sku, min(2, _pos_int(r.get('qty'))), 'refill', 'endgame_t24_refill')
        for m, mq in margins:
            sku = m['sku']
            if sku in ENDGAME_TOP6_SKUS and _held_count(m.get('held')) == 0 and _is_food_sku(pc_items, sku, m):
                add(sku, min(2, mq), 'margin', 'endgame_t24_margin')
        return plan

    if mode == 'diet':
        # 12/07 rank1: proactive bundle refill for Core Top-11 staples (held_ab <= trigger) + held==0 high-velocity food;
        # diet_fdelta junk expansion is completely removed so inventory naturally drains without starving cash cows.
        # 12/10 12:10 cand1: a sold-out (held 0) core staple customers ask for goes first, before refills of core staples
        # we still hold; same match/qty rules as the diet asked loop below, which keeps the other asks' order.
        held_now = _collect_known_held(fc, mp, ()) or set()
        for e in (fc.get('customer_asked_out_of_stock') or []) if isinstance(fc, dict) else []:
            if not isinstance(e, dict) or e.get('held'):
                continue
            opts = e.get('buy_options') if isinstance(e.get('buy_options'), list) else []
            for o in opts:
                if not isinstance(o, dict):
                    continue
                o_sku = o.get('sku')
                sh_o = _row_shelf(o, pc_items, o_sku)
                pc_sh_o = _pc_shelf(pc_items, o_sku)
                eff_sh_o = min(sh_o, pc_sh_o) if (sh_o is not None and pc_sh_o is not None) else (sh_o if sh_o is not None else pc_sh_o)
                is_short_ask = eff_sh_o is not None and eff_sh_o < 48
                if is_short_ask and o_sku in any_held_skus:
                    continue
                if _ask_matches_option(e, o, pc_items, ours_7d=ours_map.get(o_sku)):
                    spec = CORE_BUNDLE_SPECS.get(o_sku)
                    if spec is not None and o_sku not in held_now:
                        custs_raw = _finite_num(e.get('customers'))
                        custs = max(1, int(custs_raw)) if custs_raw is not None else 1
                        if is_short_ask:
                            add(o_sku, min(SHORT_ASK_MAX_CAP, custs), 'asked', f'diet_core_oos_asked({custs})',
                                max_cap=SHORT_ASK_MAX_CAP)
                        else:
                            add(o_sku, min(spec[0], custs), 'asked', f'diet_core_oos_asked({custs})')
                    break
        for r in refills:
            sku = r['sku']
            rq = _pos_int(r.get('qty'))
            if rq < 1 or not _is_food_sku(pc_items, sku, r):
                continue
            r_net = _finite_num(r.get('net'))
            if r_net is None:
                r_net = _pc_net(pc_items, sku)
            sold_24h = _finite_num(r.get('sold_24h')) or 0.0
            sh = _row_shelf(r, pc_items, sku)
            if r_net is None or r_net <= 0 or (sh is not None and sh < 48):
                continue
            spec = CORE_BUNDLE_SPECS.get(sku)
            held_all = _held_count(r.get('held'))
            held_ab = _held_count(r.get('held_ab')) if 'held_ab' in r else held_all
            if spec is not None and held_ab is not None and held_ab <= spec[1]:
                c_over = max(0, (held_all or 0) - held_ab) if held_all is not None else 0
                over_cap = 2 if c_over >= C_OVER_BUNDLE_CAP_MIN else None
                bundle_q = min(2, rq) if over_cap else (min(spec[0], max(rq, spec[0] - held_ab)) if sh is not None and sh >= 168 else min(spec[0], rq))
                add(sku, bundle_q, 'refill', f"core_bundle_refill(net={int(round(r_net))})", max_cap=over_cap)
                continue
            if _held_count(r.get('held')) != 0:
                continue
            if ((r_net >= LOW_MARGIN_NET and sold_24h >= 3)
                    or (sold_24h >= DIET_STAPLE_SOLD_24H and sh is not None and sh >= DIET_STAPLE_MIN_SHELF_H)):
                add(sku, min(2, rq), 'refill', f"diet_refill(net={int(round(r_net))})")
        for m, mq in margins:
            sku = m['sku']
            if not _is_food_sku(pc_items, sku, m):
                continue
            m_net = _finite_num(m.get('net'))
            if m_net is None:
                m_net = _pc_net(pc_items, sku)
            paid_24h = _finite_num(m.get('paid_24h')) or 0.0
            sh = _row_shelf(m, pc_items, sku)
            if m_net is None or m_net <= 0 or (sh is not None and sh < 48):
                continue
            spec = CORE_BUNDLE_SPECS.get(sku)
            held_all = _held_count(m.get('held'))
            held_ab = _held_count(m.get('held_ab')) if 'held_ab' in m else held_all
            if spec is not None and held_ab is not None and held_ab <= spec[1]:
                c_over = max(0, (held_all or 0) - held_ab) if held_all is not None else 0
                over_cap = 2 if c_over >= C_OVER_BUNDLE_CAP_MIN else None
                bundle_q = min(2, mq) if over_cap else (min(spec[0], max(mq, spec[0] - held_ab)) if sh is not None and sh >= 168 else min(spec[0], mq))
                add(sku, bundle_q, 'margin', f"core_bundle_margin(net={int(round(m_net))})", max_cap=over_cap)
                continue
            if _held_count(m.get('held')) != 0:
                continue
            if ((m_net >= ASK_MIN_NET and paid_24h >= 15)
                    or (paid_24h >= DIET_STAPLE_PAID_24H and sh is not None and sh >= DIET_STAPLE_MIN_SHELF_H)):
                add(sku, min(2, mq), 'margin', f"diet_margin(net={int(round(m_net))})")
        for e in (fc.get('customer_asked_out_of_stock') or []) if isinstance(fc, dict) else []:
            if not isinstance(e, dict) or e.get('held'):
                continue
            opts = e.get('buy_options') if isinstance(e.get('buy_options'), list) else []
            for o in opts:
                if not isinstance(o, dict):
                    continue
                o_sku = o.get('sku')
                sh_o = _row_shelf(o, pc_items, o_sku)
                pc_sh_o = _pc_shelf(pc_items, o_sku)
                eff_sh_o = min(sh_o, pc_sh_o) if (sh_o is not None and pc_sh_o is not None) else (sh_o if sh_o is not None else pc_sh_o)
                is_short_ask = eff_sh_o is not None and eff_sh_o < 48
                if is_short_ask and o_sku in any_held_skus:
                    continue
                if _ask_matches_option(e, o, pc_items, ours_7d=ours_map.get(o_sku)):
                    custs_raw = _finite_num(e.get('customers'))
                    custs = max(1, int(custs_raw)) if custs_raw is not None else 1
                    if is_short_ask:
                        add(o_sku, min(SHORT_ASK_MAX_CAP, custs), 'asked', f'diet_asked({custs})', max_cap=SHORT_ASK_MAX_CAP)
                    else:
                        spec = CORE_BUNDLE_SPECS.get(o_sku)
                        ask_q = min(spec[0], custs) if spec else min(2, custs)
                        add(o_sku, ask_q, 'asked', f'diet_asked({custs})')
                    break
        for fsku, fq in _fast_lane_rows(fc):            # B1: fast consumables lane after the food, in diet too
            add(fsku, fq, 'goods', 'goods_fast_pick')
        return plan

    if mode == 'lean':
        def _lean_ok(row):
            ha = _held_count(row.get('held'))
            if ha is not None and ha <= 1:
                return True
            spec = CORE_BUNDLE_SPECS.get(row.get('sku'))
            if spec is None:
                return False
            hab = _held_count(row.get('held_ab')) if 'held_ab' in row else ha
            return hab is not None and hab <= spec[1]
        refills = [r for r in refills if _lean_ok(r)]
        margins = [(m, mq) for m, mq in margins if _lean_ok(m)]

    def _add_refill_or_margin(row, qty_val, tier_name, label):
        over_cap = 2 if _row_c_over(row) >= C_OVER_BUNDLE_CAP_MIN else None
        q_eff = min(2, qty_val) if over_cap else min(8, qty_val)
        add(row['sku'], q_eff, tier_name, label, max_cap=over_cap)

    # 1) Lead with top proven high-margin cash cow from refill (or margin_picks if refill empty)
    if refills:
        r0 = refills[0]
        _add_refill_or_margin(r0, int(r0['qty']), 'refill', f"refill(net={r0.get('net')})")
    elif margins:
        m0, mq0 = margins[0]
        _add_refill_or_margin(m0, mq0, 'margin', f"margin(net={m0.get('net')})")

    # 2) Top market margin_pick (e.g. 새청무 쌀 5kg when our A/B stock is 0!)
    for m, mq in margins[:2]:
        _add_refill_or_margin(m, mq, 'margin', f"margin(net={m.get('net')})")

    # 3) Strict-verified customer out-of-stock asks
    for e in (fc.get('customer_asked_out_of_stock') or []) if isinstance(fc, dict) else []:
        if not isinstance(e, dict) or e.get('held'):
            continue
        opts = e.get('buy_options') if isinstance(e.get('buy_options'), list) else []
        for o in opts:
            if not isinstance(o, dict):
                continue
            o_sku = o.get('sku')
            sh_o = _row_shelf(o, pc_items, o_sku)
            pc_sh_o = _pc_shelf(pc_items, o_sku)
            eff_sh_o = min(sh_o, pc_sh_o) if (sh_o is not None and pc_sh_o is not None) else (sh_o if sh_o is not None else pc_sh_o)
            is_short_ask = eff_sh_o is not None and eff_sh_o < 48
            if is_short_ask and o_sku in any_held_skus:
                continue
            if _ask_matches_option(e, o, pc_items, ours_7d=ours_map.get(o_sku)):
                custs_raw = _finite_num(e.get('customers'))
                custs = max(1, int(custs_raw)) if custs_raw is not None else 1
                if is_short_ask:
                    add(o_sku, min(SHORT_ASK_MAX_CAP, custs), 'asked', f'asked({custs})', max_cap=SHORT_ASK_MAX_CAP)
                else:
                    add(o_sku, max(1, min(4, custs)), 'asked', f'asked({custs})')
                break

    # 4) Non-food fast-consumable goods pick only (12/07 rank1: paid_24h>=20 / 크리넥스 only, blocked while slow goods held)
    if not _has_slow_goods_held(fc):
        for gkey in ('goods_pick',):
            gp = fc.get(gkey) if isinstance(fc, dict) else None
            if (isinstance(gp, dict) and gp.get('sku') and int(gp.get('qty') or 0) > 0
                    and not gp.get('over_cost') and _is_fast_goods_pick(gp)):
                add(gp['sku'], min(3, int(gp['qty'])), 'goods', gkey)
    # 4b) B1 fast-consumable lane (크리넥스·표백제), apart from goods_pick and not blocked by slow goods held
    for fsku, fq in _fast_lane_rows(fc):
        add(fsku, fq, 'goods', 'goods_fast_pick')

    # 5) Loyal regulars due
    if isinstance(due, dict):
        for d in due.get('buy') or []:
            if not isinstance(d, dict) or not d.get('sku'):
                continue
            sku = d['sku']
            net = _pc_net(pc_items, sku)
            if net is not None and net < 0:
                continue
            add(sku, max(1, min(4, int(d.get('qty') or 1))), 'due', 'regular_due')

    # 6) Remaining profit-ranked refill & margin_picks
    for r in refills[1:]:
        _add_refill_or_margin(r, int(r['qty']), 'refill', f"refill(net={r.get('net')})")
    for m, mq in margins[2:]:
        _add_refill_or_margin(m, mq, 'margin', f"margin(net={m.get('net')})")

    # 7) 24h rolling survey + forum missed demand (food-only, skipped in lean/diet modes to prevent SKU bloat)
    if mode != 'normal':
        return plan
    md_list = []
    if isinstance(mp, dict) and isinstance(mp.get('missed_demand'), list):
        md_list.extend(mp['missed_demand'])
    if isinstance(fc, dict) and isinstance(fc.get('missed_demand'), list):
        md_list.extend(fc['missed_demand'])
    for md in md_list:
        if not isinstance(md, dict) or not md.get('sku'):
            continue
        sku = md['sku']
        src = str(md.get('src') or '')
        by_raw = _finite_num(md.get('by'))
        fd_entry = _forum_delta_entry(forum_deltas, sku)
        miss_qty = 1
        miss_reason = None

        by_int = int(by_raw) if by_raw is not None and by_raw >= 0 else 0
        md_unmet = _nonneg_int(md.get('unmet_delta'))
        md_demand = _nonneg_int(md.get('forum_demand'))
        sv_by = _nonneg_int(md.get('sv_by'))

        if src == 'forum' and fd_entry is not None:
            unmet, demand = fd_entry
            eff_demand = max(demand, by_int)
            if unmet < 1 or eff_demand < MISSED_MIN_BY:
                continue
            miss_qty = min(qty_cap, unmet)
            miss_reason = f"missed(forum,unmet={unmet}/{demand})"
        elif src == 'forum' and 'unmet_delta' in md:
            eff_demand = md_demand if md_demand is not None else by_int
            if md_unmet is None or md_unmet < 1 or eff_demand < MISSED_MIN_BY:
                continue
            miss_qty = min(qty_cap, md_unmet)
            miss_reason = f"missed(forum,unmet={md_unmet}/{eff_demand})"
        elif src == 'survey+forum' and (fd_entry is not None or md_unmet is not None):
            eff_demand = max(
                by_int,
                fd_entry[1] if fd_entry is not None else 0,
                md_demand if md_demand is not None else 0,
            )
            if eff_demand < MISSED_MIN_BY:
                continue
            if fd_entry is not None:
                unmet, demand = fd_entry
                if md_unmet is not None:
                    # `by_int = len(sv_set | fm_unmet_old)` and `md_unmet = len(fm_unmet_old)`, so
                    # `survey_only = max(0, by_int - md_unmet)` avoids double-counting overlapping buyers.
                    survey_only = max(0, by_int - md_unmet)
                    total_u = survey_only + unmet
                    sv_tag = sv_by if sv_by is not None else survey_only
                elif sv_by is not None:
                    total_u = min(by_int, sv_by + unmet) if by_int >= max(sv_by, unmet) else max(sv_by, unmet)
                    sv_tag = sv_by
                else:
                    total_u = max(1, unmet)
                    sv_tag = None
                if total_u < 1:
                    continue
                miss_qty = min(qty_cap, total_u)
                miss_reason = (
                    f"missed(survey+forum,sv={sv_tag},unmet={unmet}/{demand})"
                    if sv_tag is not None else f"missed(survey+forum,unmet={unmet}/{demand})"
                )
            else:
                # fd_entry is None, inline `unmet_delta` present from food_candidates (already deduplicated `by_int`)
                total_u = by_int if by_int > 0 else ((sv_by or 0) + md_unmet)
                if total_u < 1:
                    continue
                miss_qty = min(qty_cap, total_u)
                sv_tag = sv_by if sv_by is not None else max(0, total_u - md_unmet)
                miss_reason = f"missed(survey+forum,sv={sv_tag},unmet={md_unmet}/{md_demand if md_demand is not None else eff_demand})"
        else:
            if by_raw is None or by_raw < MISSED_MIN_BY:
                continue
            miss_reason = f"missed({md.get('src')},by={int(by_raw)})"

        md_sh = _pc_shelf(pc_items, sku)
        if md_sh is None or md_sh < MISSED_MIN_SHELF_H:     # unknown shelf -> fail-closed (review R1 M2)
            continue
        if _pc_sales(pc_items, sku) < MISSED_MIN_SALES:
            continue
        raw_net = md.get('net')
        md_net = raw_net if isinstance(raw_net, (int, float)) and not isinstance(raw_net, bool) and math.isfinite(raw_net) else _pc_net(pc_items, sku)
        if md_net is None or not math.isfinite(md_net) or md_net < MISSED_MIN_NET or _bad_history(md.get('ours_7d'), md_net, md_sh):
            continue
        add(sku, miss_qty, 'missed', miss_reason)

    return plan


def _core_target(sku, name, lp, grade, core_state):
    """Exact forum_menu CORE_STEPS/CORE_A_STEPS target for core staples (A/B), None for non-core."""
    if grade not in ('A', 'B') or not (isinstance(lp, (int, float)) and lp > 0):
        return None
    nm = str(name or '')
    if not any(w in nm for w in CORE_PRICE_WORDS):
        return None
    st = core_state.get(sku) if isinstance(core_state, dict) else None
    k = st.get('step') if isinstance(st, dict) and type(st.get('step')) is int and 0 <= st['step'] < len(CORE_STEPS) else 1
    share = CORE_A_STEPS[k] if grade == 'A' else CORE_STEPS[k]
    caps = CORE_SKU_CAPS.get(sku)
    if caps:
        share = min(share, caps[0] if grade == 'A' else caps[1])
    return int(round(lp * share)) // 10 * 10


def _ensure_quotes_and_price(tb, sku, pc_items, core_state=None):
    """Ensure every held grade of `sku` has a quote >= floor in C<=B<=A order using forum_menu core steps;
    return best shown price or None."""
    inv_res = _unwrap(tb.call('check_item_inventory', {'sku': sku}))
    if not isinstance(inv_res, dict):
        return None
    items = [it for it in (inv_res.get('items') or []) if isinstance(it, dict)]
    if not items:
        return None
    pc_row = pc_items.get(sku) if isinstance(pc_items, dict) else None
    name = pc_row[0] if isinstance(pc_row, list) and pc_row else (items[0].get('name') or '')
    msell = pc_row[5] if isinstance(pc_row, list) and len(pc_row) > 5 and isinstance(pc_row[5], (int, float)) else None
    lp = pc_row[2] if isinstance(pc_row, list) and len(pc_row) > 2 and isinstance(pc_row[2], (int, float)) else None
    kind = pc_row[1] if isinstance(pc_row, list) and len(pc_row) > 1 else None

    by_grade = {}
    for it in items:
        g = str(it.get('grade') or '').upper()[:1]
        if g not in GRADE_ORDER:
            continue
        fl = int(it.get('floor') or 0)
        pr = it.get('price')
        cur = by_grade.setdefault(g, {'floor': fl, 'price': pr})
        if fl and (not cur['floor'] or fl < cur['floor']):
            cur['floor'] = fl
        if cur['price'] is None and isinstance(pr, int) and pr > 0:
            cur['price'] = pr

    missing = {}
    prev_p = 0
    for g in GRADE_ORDER:
        if g not in by_grade:
            continue
        fl = by_grade[g]['floor']
        pr = by_grade[g]['price']
        if isinstance(pr, int) and pr > 0:
            prev_p = max(prev_p, pr)
            continue
        ct = _core_target(sku, name, lp, g, core_state or {})
        if kind == 'goods' and g == 'A' and lp and lp >= HIGH_GOODS_LIST:
            tgt = max(fl, int(lp * 0.74) // 100 * 100)
        elif ct is not None:
            tgt = max(fl, ct)
        elif msell and msell > 0:
            share = 0.80 if g == 'C' else (0.98 if g == 'B' else 1.08)
            tgt = max(fl, int(round(msell * share)))
        else:
            tgt = fl
        tgt = max(tgt, prev_p)
        if tgt > 0:
            missing[g] = tgt
            prev_p = tgt

    if missing:
        tb.call('check_item_inventory', {'sku': sku, 'quote': missing})
        for g, p in missing.items():
            by_grade[g]['price'] = p

    for g in ('A', 'B', 'C'):
        if g in by_grade and isinstance(by_grade[g].get('price'), int) and by_grade[g]['price'] > 0:
            return by_grade[g]['price']
    return None


def run_auto_supply(shop_dir, tb, now_fn=time.time, sleep_fn=time.sleep, market='https://market.ourolabs.ai',
                    log_fn=None, update_forum_fn=None, update_settle_fn=None, held_skus_fn=None):
    """Execute one complete deterministic main-loop cycle (0 LLM calls). Returns status dict with handled=True/False."""
    t0 = time.monotonic()
    now = float(now_fn())
    if is_disabled(shop_dir):
        return {'handled': False, 'reason': 'disabled'}
    tools = getattr(tb, 'tools', None)
    if not isinstance(tools, dict) or 'food_candidates' not in tools or 'buy_food_lot' not in tools:
        return {'handled': False, 'reason': 'tools_missing'}

    forum_info = None
    try:
        if update_forum_fn is not None:
            forum_info = update_forum_fn(shop_dir)
        else:
            import forum_demand as fd
            forum_info = fd.update_cache(shop_dir, base=market, max_batches=5, bootstrap_batches=15, budget_s=3.0)
    except Exception:
        forum_info = None

    settle_info = None
    try:
        if update_settle_fn is not None:
            settle_info = update_settle_fn(shop_dir)
        elif update_forum_fn is None:
            import forum_demand as fd
            settle_info = fd.update_settle_cache(shop_dir, base=market, max_batches=8, bootstrap_batches=22, budget_s=3.0)
    except Exception:
        settle_info = None

    pending = _open_pending(shop_dir)
    if pending:
        for qid, row in list(pending.items()):
            if row.get('tx_hash'):
                tb.call('buy_food_lot', {'confirm': qid})
        pending = _open_pending(shop_dir)
        if pending:
            refreshed = False
            if 'refresh_full_card' in tools and _card_stale(shop_dir, now):
                tb.call('refresh_full_card', {})
                refreshed = True
            rec = {'ts': int(now), 'event': 'blocked_unconfirmed', 'quotes': sorted(pending),
                   'card_refreshed': refreshed, 'llm_calls': 0, 'elapsed_s': round(time.monotonic() - t0, 2)}
            _log_jsonl(shop_dir, rec)
            if callable(log_fn):
                log_fn(f"[auto-supply] blocked by unconfirmed {sorted(pending)}; skipped buys (0 LLM calls)")
            return dict(rec, handled=True)

    fc = _unwrap(tb.call('food_candidates', {}))
    if not isinstance(fc, dict):
        return {'handled': False, 'reason': 'food_candidates_failed'}

    restock = fc.get('restock') if isinstance(fc.get('restock'), dict) else {}
    if not restock.get('open'):
        refreshed = False
        if 'refresh_full_card' in tools and _card_stale(shop_dir, now):
            tb.call('refresh_full_card', {})
            refreshed = True
        rec = {'ts': int(now), 'event': 'closed', 'card_refreshed': refreshed,
               'forum_cached': (forum_info or {}).get('cached') if isinstance(forum_info, dict) else None,
               'settles_cached': (settle_info or {}).get('cached') if isinstance(settle_info, dict) else None,
               'llm_calls': 0, 'elapsed_s': round(time.monotonic() - t0, 2)}
        _log_jsonl(shop_dir, rec)
        if callable(log_fn):
            log_fn(f"[auto-supply] window closed (card={'refreshed' if refreshed else 'fresh'}, 0 LLM calls)")
        return dict(rec, handled=True)

    closes_at = restock.get('closes_at') if isinstance(restock.get('closes_at'), (int, float)) else None
    mp = _unwrap(tb.call('food_candidates', {'margin': True})) or {}
    due = _unwrap(tb.call('restock_shoutout', {'op': 'due'})) if 'restock_shoutout' in tools else {}
    pc_items = _load_pc_items(shop_dir)
    core_state = _load_core_state(shop_dir)
    endgame_stage = load_endgame_stage(shop_dir)
    if endgame_stage == 't6':
        rec = {'ts': int(now_fn()), 'event': 'window_skipped', 'reason': 'endgame_t6', 'llm_calls': 0}
        _log_jsonl(shop_dir, rec)
        if callable(log_fn):
            log_fn('[auto-supply] skipped (endgame_t6 cashout mode, 0 LLM calls)')
        return dict(rec, handled=True)
    inv_mode = inventory_mode(fc)
    window_max_skus = 2 if inv_mode in ('diet', 'lean') else MAX_SKUS_PER_WINDOW
    forum_deltas = {}
    try:
        import forum_demand as fd
        forum_deltas = fd.compute_shop_forum_deltas(shop_dir, pc_items, now=float(now_fn()))
    except Exception:
        forum_deltas = {}
    plan = build_buy_plan(fc, mp, due, pc_items, forum_deltas=forum_deltas, endgame_stage=endgame_stage)
    last_pos1_sku = _last_pos1_storage_sku(shop_dir, float(now_fn()))
    plan, pos1_rotated = _rotate_pos1_starved(plan, last_pos1_sku)

    bought, tried, stopped_by = [], [], None
    attempts, goods_bought = 0, 0
    cooldown_until = 0.0

    def _exec_buy(sku, qty, tier, base_reason, is_c_retry=False):
        nonlocal attempts, goods_bought, cooldown_until, stopped_by
        if len(bought) >= window_max_skus or attempts >= MAX_ATTEMPTS:
            return 'stop', None, base_reason
        cur_t = float(now_fn())
        if closes_at is not None and cur_t > closes_at - MIN_WINDOW_LEFT_S:
            stopped_by = 'closing_soon'
            return 'stop', None, base_reason
        if cooldown_until > cur_t:
            rem = min(12.3, cooldown_until - cur_t)
            if closes_at is not None and cur_t + rem > closes_at - MIN_WINDOW_LEFT_S:
                stopped_by = 'closing_soon'
                return 'stop', None, base_reason
            try:
                sleep_fn(rem)
            except Exception:
                stopped_by = 'sleep_error'
                return 'stop', None, base_reason
            cooldown_until = 0.0
            if closes_at is not None and float(now_fn()) > closes_at - MIN_WINDOW_LEFT_S:
                stopped_by = 'closing_soon'
                return 'stop', None, base_reason
        attempts += 1
        call_start = float(now_fn())
        res = _unwrap(tb.call('buy_food_lot', {'sku': sku, 'qty': qty}))
        call_end = float(now_fn())
        cooldown_until = _next_cooldown(res, call_start, call_end, cooldown_until)
        reason_tag = base_reason
        retried_429 = False
        if isinstance(res, dict) and res.get('status') == 429:
            wf, sleep_dur = _parse_429_wait(res)
            e429 = {'sku': sku, 'qty': qty, 'tier': tier, 'ok': False, 'err': '429', 'wait': round(wf, 2)}
            if is_c_retry:
                e429['c_retry'] = True
            tried.append(e429)
            if attempts >= MAX_ATTEMPTS:
                return 'stop', res, reason_tag
            if closes_at is not None and float(now_fn()) + sleep_dur > closes_at - MIN_WINDOW_LEFT_S:
                stopped_by = 'closing_soon'
                return 'stop', res, reason_tag
            try:
                sleep_fn(sleep_dur)
            except Exception:
                stopped_by = 'sleep_error'
                return 'stop', res, reason_tag
            cooldown_until = 0.0
            if closes_at is not None and float(now_fn()) > closes_at - MIN_WINDOW_LEFT_S:
                stopped_by = 'closing_soon'
                return 'stop', res, reason_tag
            attempts += 1
            retried_429 = True
            reason_tag = base_reason + ':429_retry'
            call_start = float(now_fn())
            res = _unwrap(tb.call('buy_food_lot', {'sku': sku, 'qty': qty}))
            call_end = float(now_fn())
            cooldown_until = _next_cooldown(res, call_start, call_end, cooldown_until)
        if not isinstance(res, dict):
            entry = {'sku': sku, 'qty': qty, 'tier': tier, 'ok': False, 'err': 'tool_error'}
            if is_c_retry:
                entry['c_retry'] = True
            if retried_429:
                entry['retry_429'] = True
            tried.append(entry)
            return 'continue', None, reason_tag
        if res.get('ok'):
            bought.append({'sku': sku, 'qty': qty, 'tier': tier, 'reason': reason_tag,
                           'total': res.get('total'), 'name': str(res.get('name') or '')[:32]})
            entry = {'sku': sku, 'qty': qty, 'tier': tier, 'ok': True}
            if is_c_retry:
                entry['c_retry'] = True
            if retried_429:
                entry['retry_429'] = True
            tried.append(entry)
            if tier == 'goods':
                goods_bought += 1
            return 'bought', res, reason_tag
        err = str(res.get('error') or res.get('status') or 'refused')[:100]
        entry = {'sku': sku, 'qty': qty, 'tier': tier, 'ok': False, 'err': err}
        if is_c_retry:
            entry['c_retry'] = True
        if retried_429:
            entry['retry_429'] = True
        if res.get('status') == 429:
            wf2, _ = _parse_429_wait(res)
            entry['wait'] = round(wf2, 2)
        _attach_dues(entry, res)
        tried.append(entry)
        if res.get('paid_unconfirmed'):
            stopped_by = 'paid_unconfirmed'
            return 'stop', res, reason_tag
        if 'restock window closed' in err.lower():
            stopped_by = 'window_closed'
            return 'stop', res, reason_tag
        return 'refused', res, reason_tag

    for sku, qty, tier, reason in plan:
        if len(bought) >= window_max_skus or attempts >= MAX_ATTEMPTS:
            break
        if tier == 'goods' and goods_bought >= MAX_GOODS_PER_WINDOW:
            continue
        outcome, res, reason_tag = _exec_buy(sku, qty, tier, reason, is_c_retry=False)
        if outcome == 'stop':
            break
        if outcome in ('bought', 'continue'):
            continue
        if isinstance(res, dict) and res.get('retry') and attempts < MAX_ATTEMPTS and len(bought) < window_max_skus:
            m = RETRY_QTY_RE.search(str(res['retry']))
            if m:
                rq = int(m.group(1))
                if 1 <= rq < qty:
                    c_out, _, _ = _exec_buy(sku, rq, tier, reason_tag + ':c_retry', is_c_retry=True)
                    if c_out == 'stop':
                        break

    announced, refreshed = False, False
    if bought:
        for b in bought:
            price = None
            if 'check_item_inventory' in tools:
                price = _ensure_quotes_and_price(tb, b['sku'], pc_items, core_state=core_state)
            if 'restock_shoutout' in tools:
                args_rs = {'op': 'restocked', 'sku': b['sku']}
                if isinstance(price, int) and price > 0:
                    args_rs['price'] = price
                tb.call('restock_shoutout', args_rs)
        if 'restock_shoutout' in tools:
            tb.call('restock_shoutout', {'op': 'announce'})
            announced = True
        if 'refresh_full_card' in tools:
            tb.call('refresh_full_card', {})
            refreshed = True
    elif 'refresh_full_card' in tools and _card_stale(shop_dir, float(now_fn())):
        tb.call('refresh_full_card', {})
        refreshed = True

    rec = {
        'ts': int(float(now_fn())),
        'event': 'window_done',
        'inv_mode': inv_mode,
        'held_units': fc.get('held_units'),
        'held_skus': fc.get('held_skus'),
        'bought': bought,
        'tried': tried,
        'attempts': attempts,
        'plan_len': len(plan),
        'stopped_by': stopped_by,
        'announced': announced,
        'card_refreshed': refreshed,
        'forum_cached': (forum_info or {}).get('cached') if isinstance(forum_info, dict) else None,
        'settles_cached': (settle_info or {}).get('cached') if isinstance(settle_info, dict) else None,
        'forum_deltas_unmet': sum(1 for v in forum_deltas.values() if isinstance(v, dict) and (v.get('unmet') or 0) > 0),
        'llm_calls': 0,
        'elapsed_s': round(time.monotonic() - t0, 2),
    }
    if pos1_rotated is not None:
        rec['pos1_rotated'] = pos1_rotated
    _log_jsonl(shop_dir, rec)
    if callable(log_fn):
        summary = ', '.join(f"{b['sku']}x{b['qty']}({b['tier']})" for b in bought) or 'none'
        log_fn(f"[auto-supply] mode={inv_mode}({fc.get('held_units')}u/{fc.get('held_skus')}s) bought={len(bought)} [{summary}] attempts={attempts}/{len(plan)} "
               f"in {rec['elapsed_s']}s (0 LLM calls)")
    return dict(rec, handled=True)
