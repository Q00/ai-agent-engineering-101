"""buy_food_lot v4 (operator): only the checks on 대표님's minimum list (11/25 02:25 "안전장치 최대한 빼봐"): food or
goods (12/01 #759 "잘팔리는 비식품을 해야해": the food-only rule is lifted; goods take the same checks, their break-even
with storage 0.5%/h over GOODS_HOLD and the grade's broken-unit refund from price_ceiling), expected sale price above cost + fees (price_ceiling break-even ceiling), at most 4 per item, and a confirm that does
not lose a paid lot (same quote re-confirmed). Market facts stay: the restock window, the balance must cover the lot.
11/26 removed (no 대표님 source): no-buy while holding 2+ of the SKU, sale-price cap 20,000, cash kept for a next lot.

The market hands a lot over only after POST /api/supply {quote, tx_hash}. v1 sent that once; when it failed the
money was gone and the lot never came (seen at three other shops). Now every purchase leaves a trail in
logs/supply-pending.jsonl, written before the step it covers, latest row per quote wins:
  paying       before kit.pay (quote, sku, qty, total, unit IDs)
  unconfirmed  right after kit.pay returned (tx_hash), before the confirm; again after a failed confirm
  confirmed    the market handed the lot over (2xx; 409 'already paid for'; or after a 404 the lot is found in our
               inventory or the public ledger by unit ID / tx_hash)
  failed       the transfer was reverted on chain (no money moved): not blocking; or kit.pay gave a tx that is not
               ours (foreign_tx) while our nonce stayed the intent's (latest = pending): nothing of ours went out
  resolved     written by the operator after checking the chain by hand
The tx kit.pay gives is read on chain (11/28 02:42: the RPC gave another wallet's tx and the quote stayed open):
from = the shop wallet, to = pay.to, value = wei, input = pay.data. 'failed' needs another sender and our nonce
unmoved on two reads 10 s apart; else the row stays 'paying' (foreign_tx noted, no tx_hash) - outcome uncertain, the
operator checks. The chain cannot say: as before. {confirm, tx_hash} also reopens a foreign 'failed' row.
When the wallet gave no tx (outcome unknown), {confirm: <quote>, tx_hash: <0x...>} confirms with the tx the operator
found (agent-kit.log '[maroo] buy_food_lot sent ... tx/0x...'); the market itself checks that tx pays the quote.
A quote in 'paying' or 'unconfirmed' blocks every new purchase until args {confirm: <quote>} confirms it (the market
keeps a quote 6 h after it ran out). Confirm retries use the same quote and tx_hash and never pay. The tool stops
retrying DEADLINE seconds after it started, inside the kit's 180 s limit, so the row is always there. The operator's
alert cron reads the file and reports open quotes.
"""
import os, re, json, math, time, statistics, httpx
from runpy import run_path
BASE = 'https://market.ourolabs.ai'; RPC = 'https://rpc-testnet.maroo.io'
CONFIRM_TRIES = 5
CONFIRM_WAITS = (2, 4, 8, 16)                 # seconds between tries
CONFIRM_TIMEOUT = 15                          # seconds per confirm request
DEADLINE = 150                                # seconds after the tool started; the kit stops a tool at 180
PAY_NEEDS = 120                               # seconds to keep for the payment (receipt wait up to 90 s) and one confirm
TX = re.compile(r'0x[0-9a-fA-F]{64}')
RETRY_STATUS = (402, 429, 500, 502, 503, 504)
OPEN = ('paying', 'unconfirmed')
MAX_QTY = 6                                   # 12/07 rank1: bundle buying up to 6 for >=168h core foods (cuts fixed ~205 gas/unit)
SHORT_SHELF_MAX_QTY = 4                       # <=48h short-shelf foods remain capped at 4 per lot
GOODS_MAX_QTY = 4                             # fast-moving consumables (e.g. 크리넥스 24롤) up to 4 per lot
GOODS_FAST_SKUS = ('Ge7c7a1f6', 'G2d703bf8')  # verified fast-turnover non-food consumables (크리넥스 24롤, 유한젠 표백제 2kg)
GOODS_FAST_24H = 20                           # minimum 24h market paid sales required for non-food goods pre-buy
BEST_SELLERS_PATH = 'ops/best_sellers_data.json'
HIGH_GOODS_COST = 50000                       # high-ticket appliance/furniture unit cost threshold
HIGH_GOODS_LIST = 80000                       # list_price fallback for counting held high-ticket goods
HIGH_GOODS_MAX_HELD = 0                       # 12/06 cashmax: disable speculative high-ticket goods (12%/day storage trap)
PAY_LIMIT = 5000000                           # 11/27: = permission.pay_limit, the 5,000,000 starting balance; the 500,000
                                              # cap was ours, not a class hard limit (kit default 200,000, set by permission)
GAS = 1000                                    # credits for gas: the balance must cover the lot and its gas
SUNK_DUES_CAP = 5000                          # 12/07 cand1: exclude normal sunk storage/forum_fees (<=5,000; 41/41 historical paid <=4,973)
                                              # from single-lot marginal break-even so pos1 food lots settle cleanly instead of snowballing;
                                              # anomalous legacy dues (>5,000, e.g. 81k appliance backlog) still apply to protect cash/rank
PROFIT_MIN, PROFIT_RATE = 300, 0.10           # 11/30 (대표님 #14522): buy only what sells at cost + max(300, 10%) over break-even
SELL_HOURS = 24                               # the goal sizes qty to about a day of our sales
NEAR_EXPIRY_QTY = 2                           # a lot that expires inside SELL_HOURS: at most this many
QUOTE_429_WAIT = 8                            # 11/30 (check 00:10 #1): a quote refused with 429 and a 'wait' up to this many seconds
                                              # is asked once more in the same call, after the wait (no payment was made yet)
HOLD_HOURS = 1                                # the goal sizes qty to about 1 h of our sales: food must last longer
# owner-2215 (11/30, 대표님 19:18 "좀 남기자"): the expected sale price was the SKU's all-grade median, so C units and units
# about to turn C were bought as if they sold at the B price; 13 of 21 units bought 19:15-21:10 did not sell, nearly all
# C or short-dated (실큰두부 C sold 1,490-1,820 against a B median of 2,903). Each unit is now priced at the grade it will
# have when it is likely to sell, from our own sales of that SKU and grade. Not a new refusal rule: only the price.
GRADE_CUTS = (0.8, 0.45)                      # the market's food grade: A, B from this share of the shelf life left
SALE_HOURS = {'A': 0.7, 'B': 1.3, 'C': 7.3}   # our median hours from purchase to sale by grade (939 sales to 11/30 22:20)
C_RATIO = 0.73                                # our C median / our B median, median over the 12 SKUs with 3+ of each
SALES_PATH = 'logs/sales.jsonl'               # our sales (sku, grade, amount, ts)
OWN_RECENT_H, OWN_MIN = 24, 3                 # our last 24 h of a grade when 3+, else the whole round when 3+
# pending-1240 (12/02 12:40 check, 실큰두부 G5c96ee78): 16 quotes 10:05-12:42 were refused by the break-even
# ceiling (2 passed) while the expected B price was 3,254-3,449 (the 24 h median, held down by the morning's 3,156-3,349) and every
# B unit since 08:32 sold at 3,550 (8 of 8). The price now follows our latest sales: the median of the last OWN_LAST
# sales of the grade in the last 24 h (3+), allowed up to RECENT_CAP x the market median (only units that sold count
# and our price follows our cost, so it is not left open: review r1 I1); the whole-round fallback stays capped at the
# median. An A unit is never expected under our recent B price. Replay of the 16 refused 실큰두부 quotes (review r1 I2):
# 3 would pass (B/C lots), the A lots and the 1-unit lot stay refused, the market cap did not bind here (the recent 3,550 is 1.003 x the market's 3,538). The profit
# line (#14522 PROFIT_MIN, PROFIT_RATE, with_profit) is unchanged: only the price.
OWN_LAST = 5
RECENT_CAP = 1.35
LIST_SELL_CAP = 0.85
# owner-0910 (12/1): a SKU with no market median was priced at list x 0.6 alone. 볼락 G65152ab6 (list 27,900, no market
# sale): after the first unit expired unsold (11/30 15:18) two more lots were bought at 19:03 and 23:05; 5 bought, 0 sold,
# 46,961 lost. Its expected sale price now counts what our units of it brought (sold: the amount, expired unsold: 0),
# list x 0.6 weighing as PRIOR_UNITS units. Only the price estimate (not a new refusal rule); units still held are left out.
DECISIONS_PATH = 'logs/decisions.jsonl'       # our buys: buy_food_lot results with each unit's expires_at
PRIOR_UNITS = 1
# 12/01 #759: goods have no expiry; their cost is storage 0.5%/h (price_ceiling STORAGE) and the warranty refund of the
# grade they will have. GOODS_HOLD is the hold the break-even charges: 12 h = price_ceiling DEFAULT_HOLD and the market's
# p90 hours from supply to sale of the best-selling goods (크리넥스 3겹 24롤 Ge7c7a1f6: 239 sales, median 2.7 h, p90
# 12.6 h, ledger to seq 54272). The goal's target stays a sale inside 24 h. Only the price estimate, not a refusal rule.
GOODS_HOLD = 12
GOODS_KINDS = ('food', 'goods')
# pace (rank1 안3, 대표님 12/08 17:20 "그래 그러자 적용해"): 72 h to 12/08 17:20, 28 of our units expired unsold, 22 of
# them bought as C (포기김치 Gee21123c 5 C lots, 26-60 h left, while our C sales of it were 25 in 7 d). For a SKU of
# ours that expired in 7 d, a C unit (the quote's grade) that our 7 d C sales pace cannot reach before its expiry,
# behind the units of it we hold that expire no later, is expected to bring 0: the break-even (예상 판매가 > 원가 +
# 수수료) only prices that, as own_outcomes already counts an expired unit 0. A/B units are priced as before. Replay of
# our buys 12/01-12/06 (outcomes known): 33 of 56 expired units flagged (122,346 cost), 40 of 1,069 sold flagged (their
# profit 15,086); the all-grade variant flagged 49 sold for 19 expired. Not a sale under cost: nothing lowers a price.
PACE_H = 7 * 24                               # our sales and expiries of the SKU this recent
PACE_USE = 0.9                                # a unit must be reached inside 90% of its time left
PACE_MIN_EXPIRED = 1                          # SKUs with at least this many expired units in PACE_H only
PACE_TAIL = 32 << 20                          # bytes of decisions.jsonl read (7 days ~ 10 MB on 12/08; review M5)
# A unit is 0 or full price (not a share): a C unit our C pace cannot reach is the case to stop. Buying fewer C units
# lowers our C pace, but the rule lasts only while the SKU has an expiry in the last 7 d (review r1 M3).
_pace_cache = {}                              # (sku, paths, minute) -> own_pace: break_even and c_retry read once
_basis = {}                                   # the last break_even's unit prices, returned with the buy for the log
_sleep, _clock = time.sleep, time.time


def getj(c, url, headers=None, params=None):
    r = c.get(url, headers=headers, params=params); r.raise_for_status(); return r.json()


def post(c, url, obj, headers):
    r = c.post(url, json=obj, headers=headers)
    try:
        body = r.json()
    except ValueError:
        body = {'text': r.text[:200]}
    return r.status_code, body


def records(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('items', 'catalog', 'products', 'skus', 'data'):
            if isinstance(obj.get(k), list): return obj[k]
    return []


def skuval(x):
    return x.get('sku') or x.get('id') or x.get('item')


def has_surge(obj, sku):
    if isinstance(obj, list):
        for x in obj:
            if x == sku: return True
            if isinstance(x, dict) and sku in (x.get('sku'), x.get('id')): return True
    elif isinstance(obj, dict):
        if sku in obj: return True
        for k in ('surge', 'skus', 'items', 'prices'):
            if k in obj and has_surge(obj[k], sku): return True
    return False


def rpc(method, params, timeout=20):
    r = httpx.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=timeout); r.raise_for_status(); j = r.json()
    if j.get('error') or 'result' not in j: raise RuntimeError('RPC failed')
    return j['result']


FOREIGN_NOTE = 'rpc returned a foreign tx; no credits moved'


def _hex(s):
    s = str(s or '').lower()
    return s[2:] if s.startswith('0x') else s


def whose_tx(kit, txid, to, wei, data, deadline):
    """'ours' (from the shop wallet to pay.to for wei with pay.data, as the market checks it), 'foreign' (another
    sender), 'other' (from us, not this payment) or None when the chain cannot say (lookup failed, no such tx, an
    answer for another hash (a mixed-up RPC reply), or no time left before the deadline: then the old flow runs)."""
    tx = None
    if _clock() + 10 > deadline: return None
    for i in range(2):
        try:
            tx = rpc('eth_getTransactionByHash', [txid], 10)
        except Exception:
            tx = None
        if isinstance(tx, dict) or i or _clock() + 12 > deadline - CONFIRM_TIMEOUT: break   # keep the confirm's time
        _sleep(2)
    if not isinstance(tx, dict) or not tx.get('from'): return None
    if str(tx.get('hash') or '').lower() != str(txid).lower(): return None
    if str(tx['from']).lower() != str(kit.address('shop')).lower(): return 'foreign'
    try:
        value = int(str(tx.get('value') or '0x0'), 16)
    except ValueError:
        return 'other'
    same = str(tx.get('to') or '').lower() == str(to).lower() and value == wei
    return 'ours' if same and _hex(tx.get('input') or tx.get('data')) == _hex(data) else 'other'


NONCE_RECHECK = 10                            # s: a node behind may not show our tx yet; ask again before 'failed'


def _nonces(kit):
    try:
        return [int(rpc('eth_getTransactionCount', [kit.address('shop'), t], 10), 16) for t in ('latest', 'pending')]
    except Exception:
        return None


def not_ours(kit, qid, txid, nonce, who, deadline):
    """kit.pay gave a tx that is not this payment. Our nonce still the intent's (latest = pending) now and again
    NONCE_RECHECK s later: nothing of ours went out, 'failed'. Else (moved, unreadable, no time for the second read,
    or a tx of ours that is not this payment): the 'paying' row stays open (outcome uncertain). The re-read starts
    only 15 s or more before DEADLINE; it may use up to ~15 s of the kit's 30 s slack past DEADLINE."""
    now = _nonces(kit)
    later = None
    if who == 'foreign' and now == [nonce, nonce] and deadline - _clock() >= 15:
        _sleep(NONCE_RECHECK)
        later = _nonces(kit)
    row = {'quote': qid, 'foreign_tx': txid, 'who': who, 'nonce': nonce, 'nonce_now': now, 'nonce_later': later}
    if who == 'foreign' and now == later == [nonce, nonce]:
        row.update(state='failed', note=FOREIGN_NOTE)
        out = {'ok': False, 'quote': qid, 'foreign_tx': txid, 'error': 'the wallet RPC gave a tx that is not ours and our '
               'nonce did not move: no credits moved. Nothing to confirm; ask for a new quote and buy again'}
    else:
        if who != 'foreign':
            why = 'the wallet gave a tx of ours that is not this payment (payee, amount or data)'
        elif now is None:
            why = 'the wallet gave a foreign tx and our nonce could not be read'
        elif now == [nonce, nonce] and later is None:
            why = 'the wallet gave a foreign tx and our nonce could not be read again in time'
        else:
            why = 'the wallet gave a foreign tx and our nonce moved'
        row.update(state='paying', note=why)
        print('WARNING buy_food_lot: payment outcome uncertain for quote', qid, '(' + why + ')')
        out = {'ok': False, 'quote': qid, 'foreign_tx': txid,
               'error': 'payment outcome uncertain: ' + why + '; new purchases are blocked until checked'}
    try:
        append(pending_path(kit), row)
    except Exception as e:                      # no row: the paying row stays open, which blocks (safe side)
        print('WARNING buy_food_lot: could not write', pending_path(kit), type(e).__name__)
    return out


def _test_files(kit):
    return bool(getattr(kit, 'testing', False) or getattr(kit, 'test_files', False))


def pending_path(kit):
    return 'logs/supply-pending.test.jsonl' if _test_files(kit) else 'logs/supply-pending.jsonl'


def sends_path(kit):
    return 'logs/sends.test.jsonl' if _test_files(kit) else 'logs/sends.jsonl'


def append(path, row):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict({'ts': int(_clock())}, **row), ensure_ascii=False, separators=(',', ':')) + '\n')


def latest(path):
    """{quote: merged row} - later rows of a quote add to (and override) earlier ones."""
    out = {}
    try:
        lines = open(path, encoding='utf-8').read().splitlines()
    except FileNotFoundError:
        return out
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get('quote') is not None:
            q = str(row['quote'])
            out[q] = dict(out.get(q, {}), **row)
    return out


def unconfirmed(path):
    """Quotes that were (or may have been) paid and are not confirmed yet."""
    return {q: r for q, r in latest(path).items() if r.get('state') in OPEN}


def grade_at(left_hours, shelf):
    share = left_hours / shelf
    return 'A' if share >= GRADE_CUTS[0] else 'B' if share >= GRADE_CUTS[1] else 'C'


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def own_prices(sku, now):
    """{grade: (median amount, recent)} of our own sales of the SKU: the median of the last OWN_LAST of the last
    OWN_RECENT_H h when OWN_MIN or more there (recent True), else of the whole round when OWN_MIN or more (recent
    False). {} when the file cannot be read: then the market median (x C_RATIO for C) is used.
    A unit written twice (a correction row) counts once, the later row (review r1 M1)."""
    by_unit = {}
    try:
        with open(SALES_PATH, encoding='utf-8', errors='replace') as f:
            for line in f:
                if sku not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                amount, ts = row.get('amount'), row.get('ts')
                if (row.get('sku') == sku and row.get('grade') in ('A', 'B', 'C') and _num(amount) and amount > 0
                        and _num(ts)):
                    unit = row.get('unit')
                    key = unit if isinstance(unit, str) and unit else ('row', len(by_unit))
                    by_unit[key] = (row['grade'], ts, amount)
    except OSError:
        return {}
    seen = {}
    for grade, ts, amount in by_unit.values():
        seen.setdefault(grade, []).append((ts, amount))
    out = {}
    for grade, rows in seen.items():
        recent = [a for t, a in sorted(rows) if 0 <= now - t <= OWN_RECENT_H * 3600]   # r1 M4: none from after now
        if len(recent) >= OWN_MIN:                      # pending-1240: the latest sales, not capped by the market
            out[grade] = (statistics.median(recent[-OWN_LAST:]), True)
        elif len(rows) >= OWN_MIN:
            out[grade] = (statistics.median([a for _, a in rows]), False)
    return out


def own_outcomes(sku, now):
    """What each of our resolved units of the SKU brought: its sale amount when sold, 0 when it expired unsold (bought by
    buy_food_lot, expires_at passed, no sale). Units still held are left out. [] when a file cannot be read."""
    sold, expires = {}, {}
    try:
        with open(SALES_PATH, encoding='utf-8', errors='replace') as f:
            for line in f:
                if sku not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get('sku') == sku and _num(row.get('amount')) and row['amount'] > 0:
                    unit = row.get('unit')
                    sold[unit if isinstance(unit, str) and unit else ('row', len(sold))] = row['amount']
        with open(DECISIONS_PATH, encoding='utf-8', errors='replace') as f:
            for line in f:
                if sku not in line or 'buy_food_lot' not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                res = row.get('result') if isinstance(row, dict) and row.get('tool') == 'buy_food_lot' and row.get('ok') else None
                res = res.get('result') if isinstance(res, dict) else None
                for u in (res.get('units') if isinstance(res, dict) else None) or []:
                    if isinstance(u, dict) and u.get('sku') == sku and isinstance(u.get('unit'), str):
                        expires[u['unit']] = u.get('expires_at')
    except OSError:
        return []
    out = list(sold.values())
    out += [0] * sum(1 for u, e in expires.items() if u not in sold and _num(e) and e < now)
    return out


def own_pace(sku, now):
    """own_pace_read, kept a minute per SKU and files (break_even, then c_retry, read once)."""
    key = (sku, SALES_PATH, DECISIONS_PATH, int(now // 60))
    if key not in _pace_cache:
        if len(_pace_cache) > 64:
            _pace_cache.clear()
        _pace_cache[key] = own_pace_read(sku, now)
    exp, by = _pace_cache[key]
    return exp, dict(by)


def own_pace_read(sku, now):
    """(expired, {grade: sold}) of our units of the SKU in the last PACE_H h: expired = bought by buy_food_lot, expires_at
    inside the window, never sold; sold = our sales by grade (one per unit). (0, {}) when a file cannot be read."""
    sold_units, by_grade, expires = set(), {'A': 0, 'B': 0, 'C': 0}, {}
    seen = set()
    try:
        with open(SALES_PATH, encoding='utf-8', errors='replace') as f:
            for line in f:
                if sku not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict) or row.get('sku') != sku:
                    continue
                unit = row.get('unit')
                if isinstance(unit, str) and unit:
                    sold_units.add(unit)
                key = unit if isinstance(unit, str) and unit else row.get('order')
                ts = row.get('ts')
                if key in seen or not _num(ts) or not now - PACE_H * 3600 <= ts <= now + 60:
                    continue
                seen.add(key)
                if row.get('grade') in by_grade:
                    by_grade[row['grade']] += 1
        with open(DECISIONS_PATH, encoding='utf-8', errors='replace') as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - PACE_TAIL))
            if size > PACE_TAIL:
                f.readline()                            # a partial first line
            for line in f:
                if sku not in line or 'buy_food_lot' not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                res = row.get('result') if isinstance(row, dict) and row.get('tool') == 'buy_food_lot' and row.get('ok') else None
                res = res.get('result') if isinstance(res, dict) else None
                for u in (res.get('units') if isinstance(res, dict) else None) or []:
                    if isinstance(u, dict) and u.get('sku') == sku and isinstance(u.get('unit'), str):
                        expires[u['unit']] = u.get('expires_at')
    except (OSError, ValueError):
        return 0, {}
    exp = sum(1 for u, e in expires.items() if u not in sold_units and _num(e) and now - PACE_H * 3600 <= e < now)
    return exp, by_grade


def late_units(sku, units, grades, held_exp, now):
    """Indices of the lot's C units (the quote's grade) expected to expire unsold (see PACE_*); set() when the SKU had no
    expiry in PACE_H, held_exp is None (not known) or the pace cannot be read. grades: unused (kept for the log)."""
    if held_exp is None:
        return set()
    exp, by_grade = own_pace(sku, now)
    if exp < PACE_MIN_EXPIRED or not by_grade:
        return set()
    rate_c = by_grade.get('C', 0) / PACE_H
    held = [e for e in held_exp if _num(e) and e > now]
    lot = [i for i, u in enumerate(units) if isinstance(u, dict) and _num(u.get('expires_at'))]
    lot.sort(key=lambda i: units[i]['expires_at'])
    late = set()
    for pos, i in enumerate(lot):
        if units[i].get('grade') != 'C':
            continue                                    # A/B: priced as before
        e = units[i]['expires_at']
        ahead = sum(1 for x in held if x <= e) + pos
        if ahead + 1 > rate_c * max(0.0, (e - now) / 3600) * PACE_USE:
            late.add(i)
    if late:
        _basis['pace'] = {'late': len(late), 'ok': len(units) - len(late), 'expired_7d': exp,
                          'sold_7d': dict(by_grade), 'held_ahead': len(held), 'late_units': sorted(late)}
    return late


def no_median_base(sku, list_base, now):
    """The sale price of a SKU with no market median: list x 0.6 (list_base) as PRIOR_UNITS units, averaged with what
    our resolved units of it brought (own_outcomes)."""
    got = own_outcomes(sku, now)
    _basis['outcomes'] = len(got)
    return (PRIOR_UNITS * list_base + sum(got)) / (PRIOR_UNITS + len(got))


def expected_sells(sku, units, now, shelf, base, cap=RECENT_CAP, list_price=None):
    """Expected sale price of each unit: the grade it will have SALE_HOURS (of its grade now) from now. Its grade now is
    the worse of the quote's grade and the one its share of shelf life left gives; the quote's grade alone when the shelf
    life or expiry is unknown (B when both are). Our own price for that SKU and grade when we have one (own_prices):
    a recent one up to min(cap x base, list_price x LIST_SELL_CAP), a whole-round one never above `base` (the market
    median, or list x 0.6); without one, base, x C_RATIO for C. An A unit is never under our recent B price (pending-1240).
    cap is 1 for a SKU with no market median (review r2 M1: owner-0910's list x 0.6 rule, where an expired unit counts 0, stays the top)."""
    own, out = None, []
    lp_cap = list_price * LIST_SELL_CAP if _num(list_price) and list_price == list_price and 0 < list_price < float('inf') else None
    for u in units:
        grade = u.get('grade') if u.get('grade') in ('A', 'B', 'C') else None
        expires = u.get('expires_at')
        if shelf and _num(expires):
            left = (expires - now) / 3600
            grade = max(grade or 'A', grade_at(left, shelf))                # 'C' > 'B' > 'A': the worse one
            grade = max(grade, grade_at(left - SALE_HOURS[grade], shelf))
        grade = grade or 'B'
        if own is None:
            own = own_prices(sku, now)
        price, recent = own.get(grade) or (None, False)
        top = base * (cap if recent else 1)
        if recent and lp_cap is not None:
            top = min(top, lp_cap)
        sell = min(top, price) if price is not None else base * (C_RATIO if grade == 'C' else 1)
        b_price, b_recent = own.get('B') or (None, False)
        if grade == 'A' and b_recent:
            b_top = min(base * cap, lp_cap) if lp_cap is not None else base * cap
            sell = max(sell, min(b_top, b_price))
        out.append(sell)
        _basis.setdefault('grades', []).append(grade)
    return out


def lot_sells(sku, qty, quote, now, shelf, base, cap=RECENT_CAP, list_price=None):
    """Expected sale price of each of the qty units (units the quote does not describe: base, as before)."""
    outcomes = _basis.get('outcomes')
    _basis.clear()
    if outcomes is not None:
        _basis['outcomes'] = outcomes
    units = [u for u in quote.get('units') or [] if isinstance(u, dict)][:qty]
    sells = expected_sells(sku, units, now, shelf, base, cap, list_price=list_price)
    sells += [base] * (qty - len(sells))
    _basis.update(base=round(base, 1), sells=[round(x, 1) for x in sells])
    return sells


def lot_grade(quote):
    """The worst grade the quote's units carry; B (price_ceiling's default) when none says."""
    gs = [u.get('grade') for u in quote.get('units') or [] if isinstance(u, dict) and u.get('grade') in ('A', 'B', 'C')]
    return max(gs) if gs else 'B'


def goods_break_even(sku, qty, quote, list_price, now, pc, item, dues):
    """Goods: price_ceiling's own goods math (storage 0.5%/h over GOODS_HOLD, the grade it has by then and that grade's
    warranty refund) at the expected sale price; a SKU price_ceiling lacks: list x 0.6 with the same storage and refund."""
    grade = lot_grade(quote)
    if not item:
        sells = lot_sells(sku, qty, quote, now, None, no_median_base(sku, list_price * 0.6, now), cap=1)
        d = float(pc['DEFECT'][grade]); carrying = 1 + float(pc['STORAGE']) * GOODS_HOLD
        net = sum(s * 0.99 - 210 - d * (s * 0.99 - 210 + 206) for s in sells)
        return with_profit((net - 206 - dues) / qty / carrying) * qty, 'list x0.6 (no price_ceiling data; goods, hold %d h)' % GOODS_HOLD
    base = item[5] if item[5] is not None else \
        no_median_base(sku, item[2] * pc['DATA']['fallback']['sell_list_multiplier'], now)
    sell = int(sum(lot_sells(sku, qty, quote, now, None, base, cap=RECENT_CAP if item[5] is not None else 1, list_price=item[2] or list_price)) / qty)
    r = pc['quote'](dict(sku=sku, action='buy', cost=quote['goods'] / qty, qty=qty, batch_size=qty, lot_dues=dues, unsold=0,
                         sell=sell, hold_hours=GOODS_HOLD, grade=grade))
    if r['max_buy_cost'] is None:
        return -1, 'price_ceiling: no profitable price (goods)'
    return with_profit(r['max_buy_cost']) * qty, 'price_ceiling + profit (goods, hold %d h)' % GOODS_HOLD


def _goods_is_fast(sku, now):
    if sku in GOODS_FAST_SKUS:
        return True
    try:
        with open(BEST_SELLERS_PATH, encoding='utf-8') as f:
            data = json.load(f)
        rows = data.get('sales') if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return False
        cut = now - 86400
        cnt = sum(1 for r in rows if isinstance(r, list) and len(r) >= 2 and r[1] == sku
                  and isinstance(r[0], (int, float)) and not isinstance(r[0], bool) and cut <= r[0] <= now + 300)
        return cnt >= GOODS_FAST_24H
    except Exception:
        return False


def _finite_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _quote_dues(quote):
    """Return (storage, forum_fees, total_dues, eff_dues) safely parsed from a quote dict."""
    def _pos_int(v):
        if not _finite_num(v):
            return 0
        return max(0, int(v))
    if not isinstance(quote, dict):
        return 0, 0, 0, 0
    st = _pos_int(quote.get('storage'))
    ff = _pos_int(quote.get('forum_fees'))
    total_dues = st + ff
    eff_dues = 0 if total_dues <= SUNK_DUES_CAP else total_dues
    return st, ff, total_dues, eff_dues


def break_even(sku, qty, quote, list_price, now, kind='food', held_exp=None):
    """Most the goods of this lot may cost: price_ceiling's break-even ceiling per unit (its median paid price, fee 1% +
    210, gas, effective lot dues; unsold 0 because the goal sizes qty to sales speed) x qty.
    Normal sunk dues (storage + forum_fees <= SUNK_DUES_CAP) are separated from single-lot marginal break-even;
    anomalous huge dues (> SUNK_DUES_CAP) still apply so one small lot cannot trigger a cash cliff.
    A SKU price_ceiling has no data for falls back to selling at list x 0.6. Returns (max goods total, source).
    owner-2215: the sale price is each unit's expected price by grade and time left (lot_sells), averaged over the lot."""
    _, _, _, eff_dues = _quote_dues(quote)
    pc = run_path('ops/price_ceiling.py')
    item = pc['DATA']['items'].get(sku)
    _basis.clear()
    if (item[1] if item else kind) == 'goods':
        return goods_break_even(sku, qty, quote, list_price, now, pc, item, eff_dues)
    if not item:
        sells = lot_sells(sku, qty, quote, now, None, no_median_base(sku, list_price * 0.6, now), cap=1)
        even = (sum(sells) * 0.99 - 210 * qty - 206 - eff_dues) / qty
        return with_profit(even) * qty, 'list x0.6 (no price_ceiling data)'
    shelf = item[3]
    left = [(u['expires_at'] - now) / 3600 for u in quote.get('units') or []
            if isinstance(u, dict) and isinstance(u.get('expires_at'), (int, float))]
    if left and min(left) <= HOLD_HOURS:
        return -1, 'price_ceiling: a unit expires within %d h' % HOLD_HOURS
    remaining = min(min(left), shelf) if left else shelf
    if remaining < SELL_HOURS and qty > NEAR_EXPIRY_QTY:
        return -1, 'expires in %.0f h (< %d h of selling): buy at most %d' % (remaining, SELL_HOURS, NEAR_EXPIRY_QTY)
    goods = quote['goods']
    base = item[5] if item[5] is not None else \
        no_median_base(sku, item[2] * pc['DATA']['fallback']['sell_list_multiplier'], now)
    sells = lot_sells(sku, qty, quote, now, shelf, base, cap=RECENT_CAP if item[5] is not None else 1, list_price=item[2] or list_price)
    try:                                            # 안3 pace: a unit our pace cannot reach before its expiry brings 0
        late = late_units(sku, [u for u in quote.get('units') or [] if isinstance(u, dict)][:qty],
                          list(_basis.get('grades') or []), held_exp, now) if item[5] is not None else set()
                                                    # no market median: own_outcomes already counts expiries (review M2)
    except Exception:                               # the pace is extra: a bad file prices as before
        late = set()
    if late:
        sells = [0 if i in late else x for i, x in enumerate(sells)]
        _basis['sells'] = [round(x, 1) for x in sells]
    sell = int(sum(sells) / qty)   # floored like price_ceiling's
    r = pc['quote'](dict(sku=sku, action='buy', cost=goods / qty, qty=qty, batch_size=qty, lot_dues=eff_dues, unsold=0, sell=sell,
                         hold_hours=max(HOLD_HOURS, min(SELL_HOURS, remaining * 0.75)), remaining_hours=remaining))
    if r['max_buy_cost'] is None:
        return -1, 'price_ceiling: no profitable price'
    return with_profit(r['max_buy_cost']) * qty, 'price_ceiling + profit'


def c_retry(sku, qty, quote, goods, list_price, kind='food', held_exp=None):
    """owner-1202-0910 (대표님 #14522 "좀 남기자", 두부): 7 days to 12/02 10:05, 실큰두부 G5c96ee78 qty 4 quotes
    carrying a C unit were refused 69 of 70 (a C unit sells at our C median, ~1,480 against ~3,300 for A/B), those
    without one passed 59 of 74. The floor stays: when the lot's units other than C would pass at the same unit cost,
    say so, so the next quote is asked with that qty (a new quote draws its grades again). Text only; None otherwise."""
    units = [u for u in quote.get('units') or [] if isinstance(u, dict)][:qty]
    keep = [u for u in units if u.get('grade') != 'C']
    n = len(keep)
    if qty < 2 or len(units) != qty or not 2 <= n < qty:   # qty 1 lots carry the gas alone (refused 34 of 50)
        return None
    saved = dict(_basis)
    try:
        ceiling, _ = break_even(sku, n, dict(quote, units=keep, goods=goods * n / qty), list_price, _clock(), kind=kind,
                                **({'held_exp': held_exp} if held_exp is not None else {}))
    finally:
        _basis.clear()
        _basis.update(saved)
    if goods * n / qty > ceiling:
        return None
    return ('C 등급 %d개가 이 견적을 이익선 아래로 내렸습니다. C를 뺀 %d개는 같은 단가면 이익선 안입니다: '
            '같은 창에서 buy_food_lot {sku, qty: %d}로 새 견적을 한 번 받습니다(새 견적은 등급이 다시 정해집니다). '
            '이익선은 그대로입니다' % (qty - n, n, n))


def pace_retry(sku, qty, quote, goods, list_price, pace, held_exp):
    """안3 (review r1 M4): when the lot without its late C units passes the break-even at the same unit cost, say so, as
    c_retry does (a new quote draws its grades again). Text only; None otherwise."""
    units = [u for u in quote.get('units') or [] if isinstance(u, dict)][:qty]
    late = set(pace.get('late_units') or [])
    keep = [u for i, u in enumerate(units) if i not in late]
    n = len(keep)
    if len(units) != qty or not 1 <= n < qty:
        return None
    saved = dict(_basis)
    try:
        ceiling, _ = break_even(sku, n, dict(quote, units=keep, goods=goods * n / qty), list_price, _clock(), held_exp=held_exp)
    finally:
        _basis.clear()
        _basis.update(saved)
    if goods * n / qty > ceiling:
        return None
    return ('최근 7일 우리 C등급 판매 속도로는 C %d개가 기한 안에 팔리지 않아 이익선 아래입니다. 나머지 %d개는 같은 단가면 이익선 안입니다: '
            '같은 창에서 buy_food_lot {sku, qty: %d}로 새 견적을 한 번 받습니다(새 견적은 등급이 다시 정해집니다). 이익선은 그대로입니다'
            % (len(late), n, n))


def with_profit(even):
    """Most one unit may cost so the break-even unit cost `even` leaves max(PROFIT_MIN, PROFIT_RATE x cost) over:
    c + max(PROFIT_MIN, c x PROFIT_RATE) <= even. Under 0 when no cost leaves that profit (the lot is refused)."""
    return min(even - PROFIT_MIN, even / (1 + PROFIT_RATE))


def confirm_supply(send, quote, tx_hash, deadline=None, tries=None, waits=None):
    """send(body) -> (status, json). Confirms one paid quote with the same tx_hash; never pays.
    Returns {confirmed, status, result, attempts, error}."""
    tries = CONFIRM_TRIES if tries is None else tries
    waits = CONFIRM_WAITS if waits is None else waits
    last, n = {'status': None, 'result': None, 'error': None}, 0
    for i in range(tries):
        if deadline is not None and _clock() + CONFIRM_TIMEOUT > deadline:
            last = dict(last, error=last['error'] or 'out of time before the confirm')
            break
        n = i + 1
        try:
            st, body = send({'quote': quote, 'tx_hash': tx_hash})
        except Exception as e:                  # network: the request may or may not have arrived; asking again is safe
            last = {'status': None, 'result': None, 'error': type(e).__name__ + ': ' + str(e)[:120]}
        else:
            if 200 <= st < 300:
                return {'confirmed': True, 'status': st, 'result': body, 'attempts': n, 'error': None}
            if st == 409 and 'already paid' in json.dumps(body):
                return {'confirmed': True, 'status': st, 'result': body, 'attempts': n, 'error': None,
                        'note': 'an earlier confirm handed the lot over'}
            last = {'status': st, 'result': body, 'error': None}
            if st not in RETRY_STATUS:          # 404: the market no longer knows the quote - asking again will not help
                break
        if i < tries - 1:
            wait = waits[min(i, len(waits) - 1)]
            if deadline is not None and _clock() + wait + CONFIRM_TIMEOUT > deadline:
                last = dict(last, error=last['error'] or 'out of time')
                break
            _sleep(wait)
    return dict(last, confirmed=False, attempts=n)


def delivered(c, headers, units, tx_hash, deadline=None):
    """After a 404 (the quote is gone): did the lot reach us anyway? Our inventory or the public ledger shows it."""
    marks = [u for u in units or [] if isinstance(u, str) and u] + ([tx_hash] if tx_hash else [])
    if not marks:
        return False
    for url, h, params in ((BASE + '/api/inventory', headers, None), (BASE + '/api/ledger', None, {'after': -500})):
        if deadline is not None and _clock() + 8 > deadline:
            break
        try:
            text = json.dumps(getj(c, url, h, params))
        except Exception:
            continue
        if any(m in text for m in marks):
            return True
    return False


def settle_confirm(c, headers, kit, row, deadline, given=None, fail_state='unconfirmed'):
    """Confirm one open row; writes the outcome row. Returns the confirm result (with 'confirmed').
    given: a tx the operator supplied - kept as tx_hash only once the market confirms it (a typo must not stick), and
    not used for the ledger lookup after a 404 (only our own unit IDs and our own payment's tx count there)."""
    path, quote = pending_path(kit), str(row['quote'])
    tx = given or row.get('tx_hash')
    if not tx:
        return {'confirmed': False, 'status': None, 'result': None, 'attempts': 0,
                'error': 'no tx_hash known for this quote: the payment outcome is unknown; the operator checks the chain'}
    cc = httpx.Client(timeout=CONFIRM_TIMEOUT)
    try:
        res = confirm_supply(lambda body: post(cc, BASE + '/api/supply', body, headers), quote, tx, deadline=deadline)
    finally:
        cc.close()
    if not res['confirmed'] and res['status'] == 404 and delivered(c, headers, row.get('units'), None if given else tx, deadline):
        res = dict(res, confirmed=True, note='the quote is gone but the lot is in our inventory or the ledger')
    if res['confirmed']:
        append(path, {'quote': quote, 'tx_hash': tx, 'state': 'confirmed', 'status': res['status'], 'attempts': res['attempts']})
    else:
        append(path, dict({'tried_tx': tx} if given else {'tx_hash': tx},
                          quote=quote, state=fail_state, status=res['status'], error=res['error']))
        print('WARNING buy_food_lot: paid quote', quote, 'is not confirmed (status', res['status'], ')')
    return res


def _confirm_only(args, kit, deadline):
    quote = str(args.get('confirm'))
    row = unconfirmed(pending_path(kit)).get(quote)
    given = args.get('tx_hash')
    fail_state = 'unconfirmed'
    if not row and given is not None:           # a foreign-tx 'failed' row: the operator found our own tx after all
        old = latest(pending_path(kit)).get(quote) or {}
        if old.get('state') == 'failed' and old.get('foreign_tx'):
            row, fail_state = old, 'failed'     # a wrong tx keeps it failed (it does not start blocking buys)
    if not row:
        return {'ok': False, 'error': 'no unconfirmed paid lot with that quote in ' + pending_path(kit)}
    if given is not None:                       # the operator found the tx (outcome was unknown); the market verifies it
        if not isinstance(given, str) or not TX.fullmatch(given):
            return {'ok': False, 'error': 'tx_hash must be 0x and 64 hex digits'}
        if row.get('tx_hash') and row['tx_hash'].lower() != given.lower():
            return {'ok': False, 'error': 'this quote already has another tx_hash', 'tx_hash': row['tx_hash']}
        if row.get('who', 'foreign') == 'foreign' and given.lower() == str(row.get('foreign_tx') or '').lower():
            return {'ok': False, 'error': 'that is the foreign tx the RPC gave (another sender on chain); find our own '
                    'tx (shop wallet nonce %s)' % row.get('nonce'), 'foreign_tx': row['foreign_tx']}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=25) as c:
        res = settle_confirm(c, headers, kit, row, deadline, given=given, fail_state=fail_state)
    if res['confirmed']:
        return {'ok': True, 'confirmed': quote, 'result': res['result'], 'note': res.get('note')}
    return {'ok': False, 'paid_unconfirmed': True, 'quote': quote, 'status': res['status'], 'response': res['result'],
            'error': res['error'] or 'the market did not confirm; do not pay again, the operator is alerted'}


def run(args, kit):
    deadline = _clock() + DEADLINE
    if not isinstance(args, dict): return {'ok': False, 'error': 'args must be an object'}
    if 'confirm' in args:
        if kit.testing: return {'ok': False, 'error': 'testing mode: no confirm sent'}
        return _confirm_only(args, kit, deadline)
    sku = args.get('sku'); qty = args.get('qty')
    if not isinstance(sku, str) or not sku: return {'ok': False, 'error': 'sku required'}
    if not isinstance(qty, int) or qty < 1 or qty > MAX_QTY: return {'ok': False, 'error': 'qty must be 1 to %d' % MAX_QTY}
    waiting = unconfirmed(pending_path(kit))
    if waiting:
        return {'ok': False, 'error': 'a paid lot is not confirmed yet: call buy_food_lot {confirm: quote} first, never pay it again',
                'unconfirmed': sorted(waiting)}
    if kit.testing: return {'ok': False, 'error': 'testing mode: no purchase sent'}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=25) as c:
        inv = getj(c, BASE + '/api/inventory', headers)
        if not inv.get('restock', {}).get('open'): return {'ok': False, 'error': 'restock window closed', 'restock': inv.get('restock')}
        catalog = getj(c, BASE + '/api/catalog')
        entry = next((x for x in records(catalog) if skuval(x) == sku), None)
        if not entry: return {'ok': False, 'error': 'SKU not found in catalog'}
        kind = str(entry.get('kind', '')).lower(); name = str(entry.get('name', '')); category = str(entry.get('category', ''))
        if kind not in GOODS_KINDS: return {'ok': False, 'error': 'food or goods only'}
        list_price = entry.get('list_price')
        if not isinstance(list_price, (int, float)) or list_price <= 0: return {'ok': False, 'error': 'no list price'}
        if kind == 'food':
            sh = entry.get('shelf_hours')
            if isinstance(sh, (int, float)) and not isinstance(sh, bool) and math.isfinite(sh) and sh <= 48 and qty > SHORT_SHELF_MAX_QTY:
                return {'ok': False, 'error': '단기 식품(<=48h)은 한 번에 최대 %d개까지 매입합니다' % SHORT_SHELF_MAX_QTY}
        held_high = 0
        if kind == 'goods':
            if not _goods_is_fast(sku, _clock()):
                return {'ok': False, 'error': 'goods_slow_blocked: 저회전 비식품 선매입 차단(고속 소모품만 허용)'}
            if qty > GOODS_MAX_QTY:
                return {'ok': False, 'error': '비식품은 한 번에 최대 %d개까지 매입합니다' % GOODS_MAX_QTY}
            now_h = _clock()
            for u in inv.get('units') or []:
                if not isinstance(u, dict) or str(u.get('kind', '')).lower() != 'goods':
                    continue
                exp = u.get('expires_at')
                if isinstance(exp, (int, float)) and not isinstance(exp, bool) and 0 < exp <= now_h:
                    continue
                uc = u.get('cost')
                ulp = u.get('list_price')
                if (isinstance(uc, (int, float)) and not isinstance(uc, bool) and uc >= HIGH_GOODS_COST) or (
                        isinstance(ulp, (int, float)) and not isinstance(ulp, bool) and ulp >= HIGH_GOODS_LIST):
                    held_high += 1
            if list_price >= HIGH_GOODS_LIST:
                if qty > 1:
                    return {'ok': False, 'error': '고가 비식품은 1개씩만 매입합니다'}
                if held_high >= HIGH_GOODS_MAX_HELD:
                    return {'ok': False, 'error': '고가 비식품 동시 보유 상한(%d개) 도달: 보관료 누적 방지를 위해 기존 재고를 먼저 판매합니다' % HIGH_GOODS_MAX_HELD,
                            'held_high': held_high}
        bal = inv.get('balance', 0)
        status, quote = post(c, BASE + '/api/supply', {'sku': sku, 'qty': qty}, headers)
        # 11/30: 9 of 22 quotes refused with 429 in 24 h were never bought (21:25 감홍사과 2kg, 23:41-23:44 보리커피): the
        # next call came 3-5 s later, inside the market's wait, and got 429 again until the window closed. The quote is
        # asked before any payment, so one more ask after the wait cannot pay twice; only when the payment still fits
        wait = quote.get('wait') if status == 429 and isinstance(quote, dict) else None
        if isinstance(wait, (int, float)) and 0 <= wait <= QUOTE_429_WAIT and deadline - _clock() - wait - 0.5 >= PAY_NEEDS:
            _sleep(wait + 0.5)
            status, quote = post(c, BASE + '/api/supply', {'sku': sku, 'qty': qty}, headers)
            if status not in (200, 402): return {'ok': False, 'status': status, 'response': quote, 'asked_again_after_429': True}
        if status not in (200, 402): return {'ok': False, 'status': status, 'response': quote}
        quoted_at = round(_clock(), 3)
        st_due, ff_due, _, eff_dues = _quote_dues(quote)
        total = quote.get('total')
        pay = quote.get('pay')
        if not _finite_num(total) or not isinstance(pay, dict): return {'ok': False, 'error': 'unexpected quote format', 'response': quote, 'quoted_at': quoted_at}
        goods = quote.get('goods')
        if not _finite_num(goods): return {'ok': False, 'error': 'quote has no goods price', 'response': quote, 'quoted_at': quoted_at}
        if kind == 'goods' and (goods / qty >= HIGH_GOODS_COST or list_price >= HIGH_GOODS_LIST):
            if qty > 1:
                return {'ok': False, 'error': '고가 비식품(단가 5만 이상)은 1개씩만 매입합니다', 'goods': goods, 'quoted_at': quoted_at}
            if held_high >= HIGH_GOODS_MAX_HELD:
                return {'ok': False, 'error': '고가 비식품 동시 보유 상한(%d개) 도달: 보관료 누적 방지를 위해 기존 재고를 먼저 판매합니다' % HIGH_GOODS_MAX_HELD,
                        'held_high': held_high, 'quoted_at': quoted_at}
            q_grades = [str(u.get('grade') or '').strip().upper()[:1]
                        for u in (quote.get('units') or []) if isinstance(u, dict) and u.get('grade')]
            if any(g in ('B', 'C') for g in q_grades):
                return {'ok': False, 'error': '고가 비식품은 불량률 최소화를 위해 A등급 견적만 매입합니다', 'grades': q_grades, 'quoted_at': quoted_at}
        _basis.clear()
        held_exp = None
        if kind == 'food':                          # 안3 pace: the expiries of the units of this SKU we hold now
            held_exp = [u.get('expires_at') for u in inv.get('units') or []
                        if isinstance(u, dict) and (u.get('sku') or u.get('id') or u.get('item')) == sku]
        try:
            ceiling, source = break_even(sku, qty, quote, list_price, _clock(), kind=kind,
                                         **({'held_exp': held_exp} if held_exp is not None else {}))
        except Exception as e:
            return {'ok': False, 'error': 'break-even check failed: ' + type(e).__name__ + ': ' + str(e)[:120], 'quoted_at': quoted_at}
        basis = dict(_basis)
        if not _finite_num(ceiling) or goods > ceiling:
            out = {'ok': False, 'error': 'quote exceeds break-even ceiling', 'goods': goods, 'max_goods': ceiling, 'source': source,
                   'storage': st_due, 'forum_fees': ff_due, 'total': total, 'dues_applied': eff_dues, 'quoted_at': quoted_at,
                   'expected': basis}
            try:
                hint = c_retry(sku, qty, quote, goods, list_price, kind,
                               **({'held_exp': held_exp} if held_exp is not None else {}))
            except Exception:                           # advice only: the refusal stands as it was
                hint = None
            pace = basis.get('pace') if isinstance(basis.get('pace'), dict) else None
            if not hint and pace:
                try:
                    hint = pace_retry(sku, qty, quote, goods, list_price, pace, held_exp)
                except Exception:                       # advice only
                    hint = None
            if hint:
                out['retry'] = hint
            return out
        if not _finite_num(bal) or bal < total + GAS:   # a payment the wallet cannot cover would leave the quote unsettled
            return {'ok': False, 'error': 'the balance does not cover this lot and its gas', 'balance': bal, 'total': total,
                    'storage': st_due, 'forum_fees': ff_due, 'quoted_at': quoted_at}
        if not quote.get('quote') or not pay.get('to') or not pay.get('wei') or not pay.get('data'): return {'ok': False, 'error': 'quote/payment fields incomplete', 'quoted_at': quoted_at}
        wei = int(str(pay['wei']), 0) if isinstance(pay['wei'], str) else int(pay['wei'])
        if wei <= 0 or wei > PAY_LIMIT * 10 ** 15: return {'ok': False, 'error': 'payment is above the kit pay_limit (the starting balance)', 'total': total, 'quoted_at': quoted_at}
        qid = str(quote['quote'])
        seen = latest(pending_path(kit)).get(qid)
        if seen:                                # the market can hand the same quote out again: never pay a quote twice
            why = {'failed': ('no credits moved (the wallet gave a foreign tx)' if seen.get('foreign_tx') else
                              'its transfer was reverted') + '; the market gives a new quote about 2 minutes after this one',
                   'confirmed': 'it is already ours', 'resolved': 'the operator closed it'}.get(seen.get('state'),
                                                                                          'call buy_food_lot {confirm: quote}')
            return {'ok': False, 'error': 'this quote was already paid or tried: ' + why, 'quote': qid, 'quoted_at': quoted_at}
        if deadline - _clock() < PAY_NEEDS:      # not enough time left to pay and confirm inside the kit's limit
            return {'ok': False, 'error': 'too little time left in this call to pay and confirm; ask again', 'quote': qid, 'quoted_at': quoted_at}
        units = [u.get('unit') for u in quote.get('units') or [] if isinstance(u, dict) and u.get('unit')]
        nonce = int(rpc('eth_getTransactionCount', [kit.address('shop'), 'pending']), 16)
        append(sends_path(kit), {'purpose': 'supply', 'order': qid, 'to': pay['to'], 'amount': total, 'nonce': nonce})
        append(pending_path(kit), {'quote': qid, 'state': 'paying', 'sku': sku, 'qty': qty, 'total': total, 'units': units})
        try:
            tx = kit.pay(pay['to'], wei, pay['data'], role='shop')
        except Exception as e:
            found = TX.findall(str(e))
            if found and 'failed on chain' in str(e):     # reverted: no credits moved, nothing to confirm
                who = whose_tx(kit, found[0], pay['to'], wei, pay['data'], deadline)
                if who in ('foreign', 'other'):
                    return not_ours(kit, qid, found[0], nonce, who, deadline)
                append(pending_path(kit), {'quote': qid, 'tx_hash': found[0], 'state': 'failed'})
                return {'ok': False, 'error': 'the transfer was reverted on chain; no credits moved', 'tx_hash': found[0], 'quote': qid, 'quoted_at': quoted_at}
            if not found:                       # the paying row stays open: no new purchase until it is sorted out
                print('WARNING buy_food_lot: payment outcome unknown for quote', qid)
                return {'ok': False, 'error': 'payment outcome uncertain; verify nonce and chain before any retry; new purchases are blocked',
                        'detail': str(e)[:200], 'quote': qid, 'quoted_at': quoted_at}
            tx = found[0]
        txid = tx if isinstance(tx, str) else str(tx)
        who = whose_tx(kit, txid, pay['to'], wei, pay['data'], deadline)
        if who in ('foreign', 'other'):         # not our payment: never recorded as ours, never confirmed
            return not_ours(kit, qid, txid, nonce, who, deadline)
        for path, row in ((pending_path(kit), {'quote': qid, 'tx_hash': txid, 'state': 'unconfirmed'}),
                          (sends_path(kit), {'purpose': 'supply', 'order': qid, 'to': pay['to'], 'amount': total, 'tx_hash': txid})):
            try:
                append(path, row)
            except Exception as e:              # a record that cannot be written must not stop the confirm
                print('WARNING buy_food_lot: could not write', path, type(e).__name__)
        res = settle_confirm(c, headers, kit, {'quote': qid, 'tx_hash': txid, 'units': units}, deadline)
    out = {'sku': sku, 'name': name, 'qty': qty, 'total': total, 'storage': st_due, 'forum_fees': ff_due,
           'dues_applied': eff_dues, 'quoted_at': quoted_at, 'tx_hash': txid, 'quote': qid, 'max_goods': ceiling, 'source': source,
           'expected': basis,
           'confirm_attempts': res['attempts'], 'status': res['status'], 'result': res['result']}
    if res['confirmed']:
        return dict(out, ok=True, note=res.get('note'))
    return dict(out, ok=False, paid_unconfirmed=True,
                error='paid but the market did not confirm the lot; do not pay again: call buy_food_lot {confirm: "' + qid + '"} later')
