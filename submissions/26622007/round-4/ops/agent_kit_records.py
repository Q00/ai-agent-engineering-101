"""Run scripts/round4/agent_kit.py unchanged, plus local operating records the kit does not keep.

run_round4.sh starts the kit through this file with the same arguments:
    python submissions/26622007/round-4/ops/agent_kit_records.py run --dir ... --market ... --name ...
It wraps three kit methods from outside (the kit file is not edited) and writes, under <dir>/logs/:
  messages.jsonl   every message the agent receives (A2A, mini app) as the sender wrote it, and every answer sent
                   with reply or by the a2a handler tool without the agent (kit: Mind.deliver, Mind.reply, the a2a
                   handler's Toolbox.call; a message the handler passed on appears twice, the handler's row has
                   'via'). Not here: the kit's own 'busy' answer after the A2A wait and app_say broadcasts.
  decisions.jsonl  the full arguments and result of each buying/pricing tool call (best_sellers, price_ceiling,
                   buy_food_lot, ...), so a refused wholesale quote keeps its total, ceiling and units
and it lifts the kit's 20 MB roll-over of logs/agent-kit.log (market_kit.LOG_MAX), which overwrote the older half.
A contact a customer left for a restock notice (restock_shoutout op contact, kept in <dir>/waitlist.json only): the
contact argument of that step is always written as [연락처] in logs/react.jsonl. When the value is a name the tool
kept (the call answered saved; not the customer's own market name, a SKU id or a word these records are made of), it is also masked for the next 15
minutes in everything this process logs (react.jsonl via Mind.step_log, agent-kit.log via log, messages.jsonl,
decisions.jsonl) and blanked in place, same length, in the last 256 KB of react.jsonl, agent-kit.log, messages.jsonl
and lost_deals.jsonl (the customer's own message and the steps that read it came before the tool call).
Both files hold customer text: they stay on this machine (.gitignore) and out of the submission copy
(ops/export_submission.py keeps only the three logs the course asks for). A record that fails to write never stops
the kit.
"""
import copy
import hashlib
import json
import math
import queue
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from base64 import urlsafe_b64encode
import re
import sys
import threading
import time
from pathlib import Path
try:                                            # owner 12/01 #14808: Jev tool route hint (ops/tool_router.py)
    import tool_router
except Exception:                               # missing or broken: no hint, the kit runs as before
    tool_router = None
try:                                            # 12/06 ruleengine: zero-LLM deterministic main-loop supply/card engine
    import auto_supply
except Exception:
    auto_supply = None
try:                                            # 12/01 survey trigger (ops/survey_trigger.py): the owed survey line
    import survey_trigger
except Exception:                               # missing or broken: no survey line, replies as before
    survey_trigger = None

DECISION_TOOLS = ('best_sellers', 'price_ceiling', 'buy_food_lot', 'food_candidates', 'stock_research')
TEXT_MAX = 8000
MASK = '[연락처]'
MASK_SECONDS = 15 * 60          # a contact is masked in new records this long after the customer gave it
SCRUB_TAIL = 256 << 10          # and blanked in the last bytes already written (the same conversation)
SCRUBBED = ('react.jsonl', 'agent-kit.log', 'messages.jsonl', 'lost_deals.jsonl', 'talk.jsonl')   # talk: kit v5.2+
NO_ROLLOVER = 1 << 40
_lock = threading.Lock()
SLOT = 1200                     # s: the market's supply slot; its window opens 0 to 300 s in and stays open 180 s (/rules)
SLOT_POINTS = (150, 305)        # s into a slot: two wakes that catch any window of that slot when its time is not known
time_now = time.time            # the clock the supply wake reads (a test sets it)
PAR_MAX = 4                     # A2A conversations served at the same time, each in its own thread (대표님 11/27 00:55)
WORKER_NO = ('buy_food_lot', 'forum_post', 'write_shop_card', 'refresh_full_card')   # not from a customer's run (r1 I2, r2 M3)
REWRITE_ROOM = 25               # s: a reply this close to the A2A window goes with a line of the new values, not back
RECHECK_MAX = 3                 # items looked up again (each on its own, at the same time) right before a reply
RECHECK_BUDGET = 8              # s: look-ups not back by then count as no answer (the reply goes as written)
RECHECK_ROOM = 30               # s: a customer with less of the A2A window left than this gets the reply as written
FIRST_ROOM = 40                 # s: a first reply goes back for its checkout only with this much of the A2A window left
WAIT_NOTE_AT = 45               # s: a customer message of this run waiting this long is named to the model (12/02 0610)
STOCK_EVERY = 20                # s: a parallel run's live stock (check_item_inventory) is fetched again after this long
PAR_NOTE = ("\n\nThis run serves only the customer message(s) listed above; other customers are answered at the same "
            "time by other runs of you. Item, price and stock: say only what the 'Live stock now' list in this run (fetched "
            "just now, again every %d s) or a check_item_inventory call in this run shows, never a value from your notes "
            "or an earlier run. private_checkout looks the unit up live again and holds it; when it answers unit_held, "
            "offer what it lists instead. In this run do not buy stock, forge tools or post on the forum: reply, then "
            "sleep." % STOCK_EVERY)


def _dir_arg(argv):
    for i, a in enumerate(argv):
        if a == '--dir' and i + 1 < len(argv):
            return Path(argv[i + 1]).expanduser().resolve()
        if a.startswith('--dir='):
            return Path(a.split('=', 1)[1]).expanduser().resolve()
    return Path('.').resolve()


def _clip(v):
    if isinstance(v, str):
        return v[:TEXT_MAX]
    try:
        s = json.dumps(v, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(v)[:TEXT_MAX]
    return v if len(s) <= TEXT_MAX else s[:TEXT_MAX]


SKU_ID = re.compile(r'G[0-9a-f]{8}')                                    # the market's SKU ids are not names
HANDLE_OK = re.compile(r'[가-힣]{2,6}(-[0-9a-f]{4})?|[A-Za-z][A-Za-z0-9_-]{2,29}')    # what restock_shoutout takes as a contact
# words these records are made of: a "contact" equal to one of them (or to a tool's name) masks only its own argument
RESERVED = frozenset((
    'text data from kind task state dir via id ts in out a2a human thought action args observation op sku name '
    'customer contact order unit price prices grade qty ok result error say note want saved true false null none '
    'sleep reply forge_tool read_tool write_note reason item by wanted mind kit forge market maroo tunnel app sent '
    'completed rejected input_required tool quote total units cost floor count items more status response').split())


def _handle(v):
    v = str(v or '').strip().lstrip('@').strip()
    return v[:-1].strip() if v.endswith('님') else v


def _pattern(v, as_bytes=False):
    """v where it stands as a word of its own; never a JSON key (followed by '":').
    as_bytes is for the files, where a JSON string holds escapes: in "hi\noah" the n belongs to the \n (no "noah"
    there, and the backslash must stay), and in "\nyms979" the word starts right after the escape."""
    if not v.isascii():
        pat = re.escape(v)
    elif as_bytes:
        pat = r'(?:(?<=\\[nrtbf])|(?<![A-Za-z0-9_\\-]))' + re.escape(v) + '(?![A-Za-z0-9_-])'
    else:
        pat = '(?<![A-Za-z0-9_-])' + re.escape(v) + '(?![A-Za-z0-9_-])'
    pat += r'(?!"\s*:)'
    return re.compile(pat.encode('utf-8')) if as_bytes else re.compile(pat)


class Contacts:
    """Contact values to keep out of the records for the minutes of the conversation that gave them."""

    def __init__(self):
        self.live = {}                          # value -> (pattern, until)
        self.lock = threading.Lock()            # the mind, the A2A handlers and the kit's own threads all log

    def add(self, args, out, tools=()):
        """A restock_shoutout {op: contact} call and its answer. Returns the value when the tool kept it as a contact
        and the records should be searched for it: a value the tool refused is an ordinary word (재고없음, 콩나물)."""
        if not isinstance(args, dict) or args.get('op') != 'contact':
            return None
        res = out.get('result') if isinstance(out, dict) else None
        if not (isinstance(res, dict) and res.get('ok') is True and res.get('saved') is True):
            return None
        v = _handle(args.get('contact'))
        if (not HANDLE_OK.fullmatch(v) or SKU_ID.fullmatch(v) or v.lower() in RESERVED or v in tools
                or v in str(args.get('customer') or '')):
            return None                         # not a name, a word of the records, or the customer's own name
        with self.lock:
            self.live[v] = (_pattern(v), time.time() + MASK_SECONDS)
        return v

    def mask(self, x):
        now = time.time()
        with self.lock:
            self.live = {v: p for v, p in self.live.items() if p[1] > now}
            pats = [p for _, (p, _) in sorted(self.live.items(), key=lambda i: -len(i[0]))]
        if not pats:
            return x

        def go(v):
            if isinstance(v, str):
                for p in pats:
                    v = p.sub(MASK, v)
                return v
            if isinstance(v, dict):
                return {k: go(i) for k, i in v.items()}
            if isinstance(v, (list, tuple)):
                return [go(i) for i in v]
            return v
        return go(x)

    def step(self, entry):
        """A react.jsonl step: the contact argument itself is always masked, whatever it holds."""
        if (isinstance(entry, dict) and entry.get('action') == 'restock_shoutout' and isinstance(entry.get('args'), dict)
                and 'contact' in entry['args']):
            entry = dict(entry, args=dict(entry['args'], contact=MASK))
        return self.mask(entry)


def _scrub(path, value):
    """Blank a contact in what was written before we knew it was one (the customer's message, the step that read it).
    In place and same length ('*' for each byte) in the file's last SCRUB_TAIL bytes: the kit appends to these files
    from other threads, so nothing is rewritten, moved or shortened."""
    try:
        with _lock:
            if not path.is_file():
                return
            size = path.stat().st_size
            start = max(0, size - SCRUB_TAIL)
            with open(path, 'r+b') as f:
                f.seek(start)
                tail = f.read(size - start)
                for m in _pattern(value, as_bytes=True).finditer(tail):
                    f.seek(start + m.start())
                    f.write(b'*' * (m.end() - m.start()))
    except Exception:
        pass


def _writer(logs, contacts=None):
    def write(name, row):
        try:
            if contacts is not None:
                row = contacts.mask(row)
            line = json.dumps(dict(row, ts=round(time.time(), 3)), ensure_ascii=False, default=str)
            with _lock, open(logs / name, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except Exception:                       # a record never stops the kit
            pass
    return write


HELD_UNIT = re.compile(r'u-[A-Za-z0-9_-]{1,40}')
HELD_TEXT = ('이 단위는 다른 문의에 낸 결제서로 잠시(최대 5분) 잡혀 있고, 같은 품목·등급의 다른 단위는 이 가격으로 낼 수 없습니다. '
             '손님께는 그 단위를 지금 낼 수 없다고 알립니다(다른 손님 이야기는 하지 않음). ')
HELD_TIME = ('손님이 원한 단위면 "그 단위는 {t}까지 예약돼 있고, 그때까지 결제되지 않으면 다시 안내드릴 수도 있다"고 함께 '
             '말합니다(약속하지 않음). ')
LONG_MIN = 12                   # h: a free unit shorter than this (or of grade C) is not 'longest' (C·임박, 떨이 line's 12 h)
HELD_LONG = ('손님이 C등급이나 기한 임박(12시간 미만이거나 떨이)을 빼 달라고 했으면 C·임박 단위를 먼저 내밀지 말고 longest'
             '(C도 떨이도 아니고 남은 기한이 가장 긴 단위)부터 안내합니다. ')
HELD_NO_LONG = ('alternatives(같은 품목의 빈 단위, 싼 순 최대 6개)에는 C·임박을 뺀 단위가 없습니다. C·임박을 빼 달라고 한 손님이면 '
                '아래 조회로 다른 단위가 있는지 확인한 뒤, 없으면 그렇다고 솔직히 알리고 원하면 C·임박 단위의 등급·기한·가격을 '
                '안내합니다. ')
HELD_LOOK = ('기한을 말하거나 longest보다 긴 단위를 찾을 때는 check_item_inventory {sku}의 until(인증서와 같은 분 단위 값)로 '
             '확인합니다(alternatives는 싼 순 최대 6개라 더 긴 단위가 그 조회에만 있을 수 있고, until_kst는 시 단위 참고값). '
             '그 조회는 잡힌 단위도 보여 주니 held_unit은 다시 내밀지 않고, 조회에서만 찾은 단위로 낸 결제서가 다시 unit_held면 '
             '그 단위도 잡혀 있는 것입니다. ')
HELD_CLEAR = ('떨이 단위(clearance true)의 가격은 check_item_inventory {sku}가 그 unit에 보여 주는 clearance.price(price 없이 낼 '
              '때 결제서에 찍히는 값)로 말하고 price 없이 냅니다. ')
KST = timezone(timedelta(hours=9))


def kst_when(t, now=None, clock='%H:%M'):
    """P5 (survey-fix-1208): ops/checkout_delivery.kst_when, the one date format of every customer-facing time
    ('MM/DD HH:MM KST', with the year 'YYYY/MM/DD' when it is not the current KST year)."""
    from checkout_delivery import kst_when as when
    return when(t, now, clock)


def held_kst(until, now=None):
    """'MM/DD HH:MM KST' of an epoch-second held_until, rounded up to the minute (the hold's end, to the second), else
    None; 'YYYY/MM/DD HH:MM KST' when it falls in another KST year than now (P5)."""
    if type(until) is not int or not 1e9 < until < 1e11:
        return None
    return kst_when(-(-until // 60) * 60, now)


def alt_until(hours, now):
    """'MM/DD HH시 KST' of a unit's expiry from its hours left (rounded to 0.1 h by the tool, so 0.05 h is taken off and
    only the hour is shown, as with_until's fallback: never later than the real one, no made-up minutes; a reference
    only, the minute to say is check_item_inventory's until), else None."""
    if type(hours) not in (int, float) or not 0.05 < hours < 1e5:
        return None
    return kst_when(now + (hours - 0.05) * 3600, now, '%H시')


def _view(e):
    try:
        return json.dumps(e.view(), ensure_ascii=False)
    except Exception:
        return '\x00'                                   # never found: re-added


def _fit_view(v, limit):
    """An event view under limit characters: the oldest history entries go first, then the text is cut."""
    v = dict(v)
    while len(json.dumps(v, ensure_ascii=False, default=str)) > limit and v.get('earlier_in_this_conversation'):
        v['earlier_in_this_conversation'] = v['earlier_in_this_conversation'][1:]
    if len(json.dumps(v, ensure_ascii=False, default=str)) > limit and isinstance(v.get('text'), str):
        v['text'] = v['text'][:max(200, limit - len(json.dumps(dict(v, text=''), ensure_ascii=False, default=str)))]
    return v


# W-20261201-1250 (12/1 12:19 62e52c37; 6465 and 8165 the same checkout paid twice): a customer who says 오류 after a
# checkout hears this once, in the reply's own words (not a separate message)
PAY_LINE = '이미 보낸 결제가 체인에 있으면 다시 결제하지 마세요.'
# r2 M3 / r3 M2: 결제가 안 돼요, 막혔어요, 반영이 안 됐어요; not 오류 없이 / 에러 없이
PAY_ERR = re.compile(r'(오류|에러|error)(?! ?없)|실패|failed|결제.{0,10}(안 ?(돼|되|됩|넘어|먹)|막혔|끊겼)|반영이? ?안', re.I)
PAY_ORDER = re.compile(r'[A-Za-z0-9-]{1,80}')
PAY_HEX = re.compile(r'[0-9a-f]{64}')
PAY_TX = re.compile(r'0x[0-9a-fA-F]{64}')
CLAIMED = re.compile(r"says it is '([^'\"]{1,60})'")
# resend-1202: the tool refused a resend (dict answer, not a held_result code): nothing new went out from this call
OPEN_UNPAID_RESEND_RULE = ('payment_status_note에서 열린 시장 주문과 미결제라고 안내한 경우, 단순 결제 오류로 재전달에 '
                           '실패했다고 해서 새 결제서를 내지 않습니다. 손님께 기존 결제서를 다시 보내지 못했다고 안내합니다.')
RESEND_FAIL = ('앞 결제서를 다시 보내지 못했습니다. 이 호출로 새 결제서를 발급하거나 보내지 않았습니다. 같은 구매의 앞 결제서는 먼저 결제 내역을 확인하고 앞서 조회한 payment_status_note를 따릅니다. 그 안내에 어긋나지 않고 미결제가 확인됐거나 새 구매라면 resend 없이 '
               'unit·claim·warranty_hours로 create를 호출해 새로 냅니다(이미 결제된 단위면 도구가 already_paid로 막습니다). '
               + OPEN_UNPAID_RESEND_RULE)
RESEND_FACTS = ' refusal·grade_now·cert_grade·floor가 있으면 도구가 알려 준 거절 이유입니다'
GRADES = ('A', 'B', 'C')
# r5 M3: the tool's own refusal texts known by their exact start (the text itself is never passed on)
REFUSALS = (('이 단위는 지금 재고에 없습니다', 'not_in_stock'), ('안내할 등급이 지금 등급이나 인증서 등급과 다릅니다', 'grade_mismatch'),
            ('가격이 하한보다 낮습니다', 'below_floor'), ('price must be', 'bad_price'), ('warranty_hours must be', 'bad_warranty'))


def resend_fail(r):
    """resend-1202 r5 M3: a tool refusal of a resend call as RESEND_FAIL plus its known facts only (a refusal enum,
    grade_now / cert_grade in A, B, C, a positive integer floor); never the tool's text."""
    out = {'ok': False, 'code': 'resend_unavailable', 'error': RESEND_FAIL}
    if (info := pay_info(r.get('payment_info'))) is not None:
        out['payment_info'] = info
    e = r.get('error')
    why = next((c for t, c in REFUSALS if isinstance(e, str) and e.startswith(t)), None)
    if why:
        out['refusal'] = why
    for k in ('grade_now', 'cert_grade'):
        if r.get(k) in GRADES:
            out[k] = r[k]
    if type(r.get('floor')) is int and 0 < r['floor'] < 10 ** 9:
        out['floor'] = r['floor']
    if any(k in out for k in ('refusal', 'grade_now', 'cert_grade', 'floor')):
        out['error'] = RESEND_FAIL + RESEND_FACTS
    return out


def refund_tx_hashes(v):
    if not isinstance(v, list):
        return []
    return list(dict.fromkeys(tx.lower() for tx in v if isinstance(tx, str) and PAY_TX.fullmatch(tx)))[:6]


def pay_info(v):
    """W-20261201-1250 (대표님 12:54: the model decides): private_checkout's payment_info with checked fields only."""
    if not isinstance(v, dict):
        return None

    def num(x):
        return x if type(x) is int and 0 <= x < 10 ** 10 else None

    def ok(rx, x):
        return x if isinstance(x, str) and rx.fullmatch(x) else None
    rows = [c for c in (v.get('checkouts') if isinstance(v.get('checkouts'), list) else []) if isinstance(c, dict)]
    # Keep confirmed payments in this inquiry even when later unpaid requests fill the display window.
    def priority(i):
        r = rows[i]
        same = r.get('same_inquiry') is not False
        return (same and r.get('paid') is True, same and r.get('payment_unattributed') is True,
                same and r.get('resendable') is True, i)
    picked = sorted(range(len(rows)), key=priority)[-6:]
    cks = [{'order': ok(PAY_ORDER, c.get('order')), 'unit': ok(HELD_UNIT, c.get('unit')), 'price': num(c.get('price')),
            'age_s': num(c.get('age_s')), 'digest_hex': ok(PAY_HEX, c.get('digest_hex')), 'paid': c.get('paid') is True,
            'tx_hash': ok(PAY_TX, c.get('tx_hash')), 'settle_pending': c.get('settle_pending') is True,
            'refund_owed': c.get('refund_owed') is True, 'refund_tx_hashes': refund_tx_hashes(c.get('refund_tx_hashes')),
            'payment_unattributed': c.get('payment_unattributed') is True,
            'resendable': c.get('resendable') is True,
            'same_inquiry': c.get('same_inquiry') is not False}      # owner-1555: False = the customer's other task
           for c in (rows[i] for i in sorted(picked))]
    oo = [{'market_order': ok(PAY_ORDER, x.get('market_order')), 'age_s': num(x.get('age_s')),
           'until_kst': held_kst(x.get('until'))}
          for x in (v.get('open_market_orders') if isinstance(v.get('open_market_orders'), list) else [])[-3:]
          if isinstance(x, dict)]
    rd = ('ok', 'partial', 'unavailable', 'no_buyer')
    return {'earlier_checkouts': cks, 'earlier_checkouts_omitted': len(rows) - len(picked), 'open_market_orders': oo,
            'current_inquiry_payment_unattributed': any(c.get('same_inquiry') is not False
                                                        and c.get('payment_unattributed') is True for c in rows),
            'chain_read': v.get('chain_read') if v.get('chain_read') in rd else None,
            'market_read': v.get('market_read') if v.get('market_read') in rd else None}


def open_unpaid_note(info):
    """Model guidance for one unambiguous same-inquiry checkout; not authorization to sign or send."""
    if not isinstance(info, dict) or info.get('chain_read') != 'ok' or info.get('market_read') != 'ok':
        return None
    rows, orders = info.get('checkouts'), info.get('open_market_orders')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    if not isinstance(orders, list) or not any(isinstance(o, dict) and isinstance(o.get('market_order'), str)
                                              and PAY_ORDER.fullmatch(o['market_order']) for o in orders):
        return None
    row = rows[0]
    if (row.get('same_inquiry') is True and row.get('paid') is False and 'tx_hash' in row and row['tx_hash'] is None
            and row.get('settle_pending') is False and row.get('refund_owed') is False
            and row.get('payment_unattributed') is not True
            and row.get('resendable') is True):
        return ('Say "결제 내역은 아직 확인되지 않았어요." An open market order alone does not show payment. '
                'For an ordinary payment error, if asked for the checkout again, use create with resend: true '
                'for the same checkout. Say it is the same one only after the tool confirms reuse. '
                'Do not issue a new checkout for an ordinary payment error, including if resend is refused.')
    return None


def pay_error_line(said, reply):
    """The line to put in front of a reply's prose when the customer's message names an error and the reply does not
    say it yet (r1 M7: in front, inside what the customer reads)."""
    return PAY_LINE + '\n' if PAY_ERR.search(str(said or '')) and PAY_LINE not in str(reply or '') else ''


def _had_checkout(logs, task, tail=1 << 22):
    """True when this conversation had a checkout (an issued or delivery_bound line of its task, last 4 MB)."""
    try:
        p = logs / 'checkouts.jsonl'
        with open(p, 'rb') as f:
            f.seek(max(0, p.stat().st_size - tail))
            data = f.read().decode('utf-8', 'replace')
        return any(task in line and ('"issued"' in line or '"delivery_bound"' in line) for line in data.splitlines())
    except Exception:
        return False


OPEN_SKU = re.compile(r'[A-Za-z0-9_-]{1,40}')
HELD_OWN = ('잡고 있는 결제서({o})는 이 손님이 다른 대화에서 받은 결제서입니다(발급됨). 그 결제 여부를 지금 확인하지 못해 이 대화에서 '
            '새로 내지 못했습니다(cand1-1212-0310: 확인된 미결제면 가게가 닫고 여기서 냅니다). 발급한 적이 없다고 '
            '말하지 않습니다. 손님 쪽에서 그 결제서가 되면 그것으로 결제하면 되고, 안 되면 아래 시각 뒤에 새로 낼 수 있다고 안내합니다. ')


def held_result(r, now=None, wanted=None):
    """private_checkout create answered code unit_held (or reissue_wait): pass only checked fields (no tool text) to
    the model so it can offer a free unit of the same item at that unit's floor or more. None for any other result."""
    if isinstance(r, dict) and r.get('code') == 'no_quote':
        return {'ok': False, 'code': 'no_quote',
                'error': '이 품목·등급 안내가가 아직 없습니다. 가격을 정해 price로 넘기거나 check_item_inventory {sku, quote}로 먼저 정합니다'}
    if isinstance(r, dict) and r.get('code') in ('already_paid', 'resend_unavailable'):
        o = r.get('order')
        o = o if isinstance(o, str) and PAY_ORDER.fullmatch(o) else None
        refund_hashes = refund_tx_hashes(r.get('refund_tx_hashes'))
        if r['code'] == 'already_paid' and r.get('refund_owed') is True:    # review-v2 M2
            err = (f'결제서({o or "?"})에 환불이 필요한 송금이 있습니다. 환불 확인에는 refund_tx_hashes만 사용하고 '
                   f'목록이 비어 있으면 대상 송금을 확인 중이라고 안내합니다. 같은 단위에 다시 결제하지 않도록 이 문장을 넣습니다: {PAY_LINE}')
        elif r['code'] == 'already_paid':         # the one hard rule (W-20261201-1250)
            err = (f'이 단위는 이 손님에게 앞서 낸 결제서({o or "?"})로 이미 결제가 들어왔습니다. 같은 단위의 새 결제서는 낼 수 '
                   f'없습니다. 손님께 결제를 확인하고 있다고 답하고, 이 문장을 그대로 넣습니다: {PAY_LINE}')
        elif r.get('reason') == 'payment_unattributed':
            err = ('어느 결제서에 입금됐는지 확인하고 있습니다. 결제서를 새로 발급하거나 다시 보내지 않았습니다. '
                   '확인이 끝날 때까지 다시 결제하지 마시라고 안내합니다.')
        elif r.get('reason') in ('dead', 'sold'):  # resend-1202 r4 M2, r5 I1: a dead or sold latest usually means money came in
            err = ('이 문의의 마지막 결제서는 더는 쓸 수 없어(단위 판매·정산 거절·환불 대상·미배송 등) 다시 보내지 않았고, 더 이른 결제서도 '
                   '보내지 않습니다. 이 호출로 새 결제서를 발급하거나 보내지 않았습니다. 먼저 private_checkout status로 payment_info를 '
                   f'봅니다. 결제가 들어와 있으면 손님께 다시 결제하지 마시라고 하고 이 문장을 그대로 넣습니다: {PAY_LINE} '
                   '빈 목록이나 다른 결제서의 정보는 미결제 확인이 아닙니다. 목록에서 빠진 항목도 미결제가 아닙니다. 해당 결제의 미결제가 확인되기 전에는 '
                   '같은 구매에 새 결제서를 내지 않습니다(대체 단위도 마찬가지).')
        elif r.get('reason') == 'ambiguous':      # resend-1202 r1 M2: two SKUs of the inquiry are live
            err = ('이 문의에 품목이 둘 이상 열려 있어 어느 결제서를 다시 보낼지 정할 수 없습니다. 새 결제서를 발급하거나 보내지 '
                   '않았습니다. 품목을 특정하지 못하면 어느 결제서인지 먼저 확인합니다. 단위가 확인되면 그 unit을 넣어 resend: true로 다시 호출합니다')
        else:                                     # resend-1202: says nothing went out, and how to issue a new one
            err = ('앞 결제서를 그대로 다시 보낼 수 없습니다(없거나, 다른 단위·가격·조건이거나, 낸 지 2분이 지났습니다). '
                   '새 결제서를 발급하거나 보내지 않았습니다. payment_info와 앞서 조회한 payment_status_note를 따릅니다. 그 안내에 따라 새 결제서가 필요하면 resend 없이 '
                   'unit·claim·warranty_hours로 다시 호출해 새로 냅니다(이미 결제된 단위면 도구가 already_paid로 막습니다). '
                   + OPEN_UNPAID_RESEND_RULE)
        out = {'ok': False, 'code': r['code'], 'order': o, 'tx_hash': PAY_TX.fullmatch(r['tx_hash']) and r['tx_hash']
               if isinstance(r.get('tx_hash'), str) else None, 'refund_tx_hashes': refund_hashes,
               'payment_info': pay_info(r.get('payment_info')),
               'error': err}
        if r['code'] == 'resend_unavailable':     # resend-1202 r1 M2: the enum only
            out['reason'] = r.get('reason') if r.get('reason') in (
                'no_earlier_checkout', 'ambiguous', 'dead', 'sold', 'payment_unattributed') else None
        return out
    if isinstance(r, dict) and r.get('code') == 'reissue_wait':
        until = r.get('held_until')
        return {'ok': False, 'code': 'reissue_wait', 'held_until': until if type(until) is int else None,
                'held_until_kst': held_kst(until),
                'error': '이 문의에서 같은 단위를 15분 넘게 다시 발급해 잠시 멈췄습니다. 이미 보낸 결제서는 그대로 쓸 수 있습니다. '
                         'held_until 전에는 다시 발급하지 않습니다.'}
    if isinstance(r, dict) and r.get('code') == 'unpaid_checkout_open':
        raw_oc = r.get('open_checkout') if isinstance(r.get('open_checkout'), dict) else {}
        o = raw_oc.get('order') if isinstance(raw_oc.get('order'), str) and PAY_ORDER.fullmatch(raw_oc['order']) else None
        sku = raw_oc.get('sku') if isinstance(raw_oc.get('sku'), str) and OPEN_SKU.fullmatch(raw_oc['sku']) else None
        unit = raw_oc.get('unit') if isinstance(raw_oc.get('unit'), str) and HELD_UNIT.fullmatch(raw_oc['unit']) else None
        grade = raw_oc.get('grade') if raw_oc.get('grade') in GRADES else None
        price = raw_oc.get('price') if type(raw_oc.get('price')) is int and 0 < raw_oc['price'] < 10 ** 9 else None
        age_s = raw_oc.get('age_s') if type(raw_oc.get('age_s')) is int and 0 <= raw_oc['age_s'] < 10 ** 7 else None
        exp_s = raw_oc.get('expires_in_s') if type(raw_oc.get('expires_in_s')) is int and 0 <= raw_oc['expires_in_s'] < 10 ** 7 else None
        oc = {'order': o, 'sku': sku, 'unit': unit, 'grade': grade, 'price': price, 'age_s': age_s, 'expires_in_s': exp_s}
        paid_flag = r.get('paid') is True
        unattr_flag = r.get('payment_unattributed') is True
        same_turn = r.get('same_turn') is True
        cr = r.get('chain_read') if r.get('chain_read') in ('ok', 'partial', 'unavailable') else None
        tx = r.get('tx_hash') if isinstance(r.get('tx_hash'), str) and PAY_TX.fullmatch(r['tx_hash']) else None
        desc_parts = [x for x in (
            o,
            f'품목 {sku}' if sku else None,
            f'{grade}등급' if grade else None,
            f'{price:,}크레딧' if price is not None else None,
        ) if x]
        desc = ', '.join(desc_parts) if desc_parts else '?'
        if paid_flag:
            err = (f'같은 대화의 앞선 다른 품목 결제서({desc})에 이미 결제가 들어와 있거나 정산 진행 중입니다. '
                   '이번 호출로 새 결제서를 발급하거나 교체하지 않았습니다. 손님께 앞 결제를 확인 중이며 다시 결제하지 마시라고 '
                   f'안내하고, 이 문장을 그대로 넣습니다: {PAY_LINE} 정산이 끝난 뒤 다음 상품 결제서를 발급하세요.')
        elif unattr_flag:
            err = (f'같은 대화의 앞선 다른 품목 결제서({desc})에 귀속 미확정 결제/정산 기록이 있어 새 결제서를 '
                   '발급하거나 교체하지 않았습니다. 손님께 앞 결제 내역을 확인 중이며 확인이 끝날 때까지 다시 결제하지 '
                   '마시라고 안내하고 state는 input_required로 답하세요.')
        elif cr in ('unavailable', 'partial'):
            err = (f'같은 대화의 앞선 다른 품목 결제서({desc})의 체인 결제 여부를 지금 확인할 수 없어 새 결제서를 '
                   '발급하거나 교체하지 않았습니다. 손님께 앞 결제서 결제 완료 여부를 먼저 확인해 달라고 안내하고 '
                   'state는 input_required로 답하세요.')
        elif same_turn:
            err = (f'이번 답장에서 이미 다른 품목 결제서({desc})를 발급했습니다. 한 답장에는 결제서 1장만 보낼 수 있고, '
                   '손님 결제 슬롯도 가게당 1장입니다. 이번 호출로 새 결제서를 발급하지 않았습니다. 먼저 앞 품목 결제서를 보내고 '
                   '결제 완료 뒤 다음 상품 결제서를 요청하시도록 안내하세요(이번 답장의 앞 결제서를 취소하려면 reply에 '
                   'checkout_cancel을 사용하세요).')
        else:
            err = (f'같은 대화에 아직 결제 완료되지 않은 다른 품목 결제서({desc})가 열려 있습니다. 손님 결제 슬롯은 가게당 '
                   '1장뿐이라 새 결제서를 보내면 앞 결제서가 덮어써져 매출 증발·이중입금이 생깁니다. 이번 호출로 새 결제서를 '
                   '발급하지 않았습니다. 손님이 두 품목 모두 구매하려 하면 먼저 앞 결제서 결제를 완료한 뒤 다음 메시지에서 '
                   '이번 상품 결제서를 요청해 달라고 안내하세요(state input_required). 손님이 앞 품목을 명시적으로 '
                   '취소·거절하고 이번 품목만 구매하겠다고 한 경우에만 replace_unpaid: true로 교체 발급하세요.')
        out = {'ok': False, 'code': 'unpaid_checkout_open', 'open_checkout': oc, 'error': err}
        if paid_flag:
            out['paid'] = True
            out['tx_hash'] = tx
            out['payment_info'] = pay_info(r.get('payment_info'))
        elif unattr_flag:
            out['payment_unattributed'] = True
            out['payment_info'] = pay_info(r.get('payment_info'))
        elif cr in ('unavailable', 'partial'):
            out['chain_read'] = cr
            out['payment_info'] = pay_info(r.get('payment_info'))
        elif same_turn:
            out['same_turn'] = True
        elif isinstance(r.get('payment_info'), dict):
            out['payment_info'] = pay_info(r.get('payment_info'))
        return out
    if not isinstance(r, dict) or r.get('code') != 'unit_held' or not isinstance(r.get('alternatives'), list):
        return None
    alts, now = [], time.time() if now is None else now
    for x in r['alternatives'][:6]:
        if not isinstance(x, dict):
            continue
        unit, grade, floor, hours = x.get('unit'), x.get('grade'), x.get('floor'), x.get('hours_left')
        if (isinstance(unit, str) and HELD_UNIT.fullmatch(unit) and grade in ('A', 'B', 'C')
                and type(floor) is int and floor > 0
                and (hours is None or (type(hours) in (int, float) and hours == hours and abs(hours) < 1e6))):
            cl = x.get('clearance')
            cp = cl.get('price') if isinstance(cl, dict) else None
            alts.append({'unit': unit, 'grade': grade, 'floor': floor, 'hours_left': hours,
                         'until_kst': alt_until(hours, now), 'clearance': type(cp) is int})
    until = r.get('held_until')
    # 메인 11/27 18:10 (7f2b4297, a57f3944, 33647847): a customer who leaves out C·임박 hears the longest-dated free unit
    # first, and when the unit they wanted is held, when that checkout ends. Order and floors unchanged (no new guard).
    good = [x for x in alts if x['grade'] != 'C' and not x['clearance']
            and (x['hours_left'] is None or x['hours_left'] >= LONG_MIN)]
    longest = max(good, key=lambda x: (x['hours_left'] is None, x['hours_left'] or 0, x['grade'] == 'A')) if good else None
    own = r.get('own_other') is True            # review owner-1555 I1: the customer's own checkout, another conversation
    own_order = r.get('own_order') if own and isinstance(r.get('own_order'), str) and PAY_ORDER.fullmatch(r['own_order']) \
        else None
    return {'ok': False, 'code': 'unit_held', 'held_until': until if type(until) is int else None,
            'held_until_kst': held_kst(until, now), 'alternatives': alts, 'longest': longest,
            'own_other': own, 'own_order': own_order,
            'held_unit': wanted if isinstance(wanted, str) and HELD_UNIT.fullmatch(wanted) else None,
            'error': (HELD_OWN.format(o=own_order or '?') if own else '')
            + HELD_TEXT + (HELD_TIME.format(t=held_kst(until, now)) if held_kst(until, now) else '')
            + ((HELD_LONG if longest else HELD_NO_LONG) + HELD_LOOK if alts else '')
            + (HELD_CLEAR if any(x['clearance'] for x in alts) else '') + ('손님이 원하면 alternatives의 단위를 그 하한가(floor) 이상으로 다시 제안하고, 손님이 받아들이면 그 단위로 '
                                  '결제서를 냅니다.' if alts else '같은 품목의 다른 재고는 없습니다. held_until 뒤에 다시 확인합니다.')}


def _task_order(path, task, issued):
    """The first of task, task-2, task-3, ... not yet used by a checkout of this conversation."""
    used = {getattr(c, 'order', None) for c in issued}
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                if task in line:
                    try:
                        used.add(str(json.loads(line).get('order')))
                    except (ValueError, AttributeError):
                        pass
    except OSError:
        pass
    n = 1                                       # used is finite, so this always ends
    while (task if n == 1 else f'{task}-{n}') in used:
        n += 1
    return task if n == 1 else f'{task}-{n}'


def _answered_before(logs, task, tail=1 << 20):
    """True when this conversation already had an answer or a checkout (11/28 Top2: first answers only, never a
    second checkout): an 'out' line of the task in messages.jsonl or any line of it in checkouts.jsonl (last 4 MB each).
    Unreadable: True (nothing goes back)."""
    try:
        for name, out_only in (('messages.jsonl', True), ('checkouts.jsonl', False)):
            p = logs / name
            if not p.exists():
                continue
            with open(p, 'rb') as f:
                f.seek(max(0, p.stat().st_size - tail))
                data = f.read().decode('utf-8', 'replace')
            key = ('"task": "%s"' % task) if out_only else task     # checkouts: the order id is the task (task-2 ...)
            for line in data.splitlines():
                if key in line and (not out_only or '"dir": "out"' in line):
                    return True
    except Exception:
        return True
    return False


def _menu_hook(ak, shop_dir):
    """Start ops/forum_menu.py's thread (and ops/contact_book.py's) once, after the kit has joined the market as the shop (it needs that token).
    Any failure to start leaves the kit as it was."""
    join = ak.mk.Market.join
    started = []

    def join_rec(self, role, *args, **kwargs):
        out = join(self, role, *args, **kwargs)
        if role == 'shop' and not started:
            started.append(True)
            try:
                import forum_menu
                forum_menu.start(shop_dir, self, shop_dir / 'tools' / 'restock_shoutout' / 'logic.py')
            except Exception as e:                      # noqa: BLE001  the shop runs without its menu
                print(f'[forum_menu] not started: {type(e).__name__}: {e}', flush=True)
            try:                                        # 12/1 contact book + one-to-one A2A first contact
                import contact_book
                contact_book.start(shop_dir, self)
            except Exception as e:                      # noqa: BLE001  the shop runs without it
                print(f'[contact_book] not started: {type(e).__name__}: {e}', flush=True)
        return out

    ak.mk.Market.join = join_rec


COMMON = {'정식수입', '국내산', '국산', '무항생제', '상온보관', '유기농', '당일수확', '산지직송', '무농약', '본사공식', '상등급'}
NAMES, _names_lock = {}, threading.Lock()      # sku -> shown name, from every answer that had names (all runs)
FULL_NAMES = {}      # P9 (survey-fix-1208): sku -> the market's original product name (check_item_inventory full_names)
_CATALOG_NAMES = None
_COMPACT_FULL_NOTE = (
    'full_names: SKU별 시장 카탈로그 원래 상품명. 조건 확인에만 쓰고 손님께 부르는 이름은 items의 name만 씁니다. 손님이 '
    '말한 조건(상온보관·멸균·국산·무항생제·냉장·용량 등)과 같은 뜻의 말이 full_names에 있으면(띄어쓰기 차이 포함) 확인된 '
    '사실로 답하고 "확인되지 않았다"고 쓰거나 그 이유로 결제서를 거두지 않습니다'
)


def _catalog_full_name(sku):
    """Lookup original market catalog product name for `sku` from FULL_NAMES or ops/price_ceiling_data.json (safe on miss)."""
    global _CATALOG_NAMES
    if not isinstance(sku, str) or not sku.strip():
        return None
    with _names_lock:
        cached = FULL_NAMES.get(sku)
        if isinstance(cached, str) and cached.strip():
            return cached
        if _CATALOG_NAMES is None:
            loaded = {}
            try:
                pc_path = Path(__file__).resolve().parent / 'price_ceiling_data.json'
                raw = json.loads(pc_path.read_text(encoding='utf-8'))
                items = raw.get('items') if isinstance(raw, dict) else None
                if isinstance(items, dict):
                    for k, row in items.items():
                        if isinstance(k, str) and isinstance(row, list) and row and isinstance(row[0], str) and row[0].strip():
                            loaded[k] = ' '.join(row[0].split())[:200]
            except Exception:
                loaded = {}
            _CATALOG_NAMES = loaded
        found = _CATALOG_NAMES.get(sku)
        if found:
            FULL_NAMES.setdefault(sku, found)
        return found
SIZE_RE = re.compile(r'\d+(?:\.\d+)?(?:kg|ml|g|l|개입|구|입|팩|개|병|판|캔|봉|펫)', re.I)


def told_from(res, by_id=False):
    """{sku: {'name', 'count', 'prices': {grade: price}}} from a check_item_inventory answer: the whole shop (skus; names
    left out when the shop is large) or one item ({sku}: count is the whole SKU, items are its first units with the
    shown name). Prices only where set: a first quote is not a change (review I2). Clearance prices are not read: they
    move with the clock, and private_checkout issues at the price of the moment by itself."""
    out = {}
    if not isinstance(res, dict) or res.get('ok') is False:
        return out
    def n_of(g):                                        # owner-1202 ③: no per-SKU count; the grades' [n, ..] sum
        ns = [v[0] for v in g.values() if isinstance(v, list) and v and type(v[0]) is int]
        return sum(ns) if ns and len(ns) == len(g) else None
    for s in res.get('skus') or []:
        if isinstance(s, dict) and isinstance(s.get('sku'), str):
            g = s.get('grades') if isinstance(s.get('grades'), dict) else {}
            # owner-1202-0910: a grade is [n, price, floor, hours_left] now (names fit); the old {'price': ..} still read
            price = lambda v: (v.get('price') if isinstance(v, dict) else v[1] if isinstance(v, list) and len(v) > 1 else None)
            out[s['sku']] = {'name': s.get('name') if isinstance(s.get('name'), str) else None,
                             'count': s.get('count') if type(s.get('count')) is int else n_of(g),
                             'prices': {str(k): price(v) for k, v in g.items() if type(price(v)) is int}}
    asked = res.get('sku') if isinstance(res.get('sku'), str) else None
    items = [i for i in res.get('items') or [] if isinstance(i, dict) and isinstance(i.get('sku'), str)]
    one = asked is not None and all(i['sku'] == asked for i in items) and type(res.get('count')) is int
    for i in items:
        t = out.setdefault(i['sku'], {'name': None, 'count': res['count'] if one else None, 'prices': {}})
        if isinstance(i.get('name'), str):
            t['name'] = i['name']
        if type(i.get('price')) is int:
            t['prices'].setdefault(str(i.get('grade')), i['price'])
    if by_id and one and not items and res['count'] == 0:   # asked by its SKU id and none left (r2 M3, r3 I1)
        out.setdefault(asked, {'name': None, 'count': 0, 'prices': {}})
    full = res.get('full_names') if isinstance(res.get('full_names'), dict) else {}
    with _names_lock:
        NAMES.update({k: v['name'] for k, v in out.items() if v['name']})
        # a cut name (note_full_cut, ends short of the whole) is still the start of the original; kept as given
        FULL_NAMES.update({k: ' '.join(v.split())[:200] for k, v in full.items()
                           if isinstance(k, str) and isinstance(v, str) and v.strip()})
    return out


def wait_note(events, now, wait=80):
    """12/02 06:10 check (후보 1): 8 customer messages got the kit's busy answer on 12/02 (1 a day before) after 82-107 s.
    The runs looked items up one by one (7-12 steps before the reply; 453599c4 03:57 nine vegetable names, 462b97ce
    05:12 six lookups) and each model step took longer from 12/01 ~23h (a step with no tool: median 3-4 s -> 5-6 s, p90
    5-6 s -> 10-30 s), so the reply came after the 80 s. Nothing tells the model how long the customer has waited.
    For each message of this run not answered yet that has waited WAIT_NOTE_AT s or more (and is still inside the
    window), one line saying so, '' when none. Advice only: nothing is blocked, sent or cut."""
    late = []
    for e in events or ():
        try:
            if getattr(e, 'kind', None) != 'a2a' or e.done.is_set():
                continue
            age = now - float(getattr(e, 'at', now))
        except Exception:
            continue
        if WAIT_NOTE_AT <= age < wait and all(e.id != i for i, _ in late):
            late.append((e.id, int(age)))
    if not late:
        return ''
    return ("\n\nTime: customer message " + ', '.join(f'{i} has waited {a} s' for i, a in late)
            + f" of the {int(wait)} s it waits for your reply; after {int(wait)} s the customer gets a busy answer and your "
            "reply can no longer go. Reply to it in this step with what you have already checked: no more lookups first. "
            "If the customer asked for a checkout and you already confirmed the unit, issue it (private_checkout create) "
            "and reply right after. Say plainly what you could not check yet. customer_memory update comes after the reply.")


def merge_told(told, new):
    """Field by field: a whole-shop answer without names keeps the name an earlier answer gave (review r1 I1)."""
    for k, v in new.items():
        old = told.get(k) or {}
        told[k] = {'name': v.get('name') or old.get('name'),
                   'count': v['count'] if v.get('count') is not None else old.get('count'),   # by-name: none (r2 I1)
                   'prices': dict(old.get('prices') or {}, **(v.get('prices') or {}))}
    return told


def named_in(text, sku, name):
    """The reply speaks of this SKU: its id, its shown name as one word (spaces left out), or a word of the name
    together with every size of it (계란 and 20구 for 계란20구); a product word alone names every egg (review r1 I3)."""
    if sku in text:
        return True
    if not name:
        return False
    flat = re.sub(r'\s+', '', text)
    if re.sub(r'\s+', '', name) in flat:
        return True
    sizes = [x.lower() for x in SIZE_RE.findall(name)]
    words = [w for w in re.findall(r'[가-힣]{2,}', SIZE_RE.sub(' ', name)) if w not in COMMON]
    low = flat.lower()                          # 20구 is not inside 120구 (r2 M1)
    return bool(sizes) and any(w in text for w in words) and all(re.search(r'(?<![\d.])' + re.escape(z), low) for z in sizes)


def stock_changes(old, new):
    """What moved between what the model was told and the live answer now: sold out, or a set price that is another
    now. Fewer left is not (other customers buy all the time; review r1 I3); a first price is not (review I2)."""
    out = []
    if type(old.get('count')) is int and old['count'] > 0 and new.get('count') == 0:
        out.append('지금 재고 없음')
    for g, p in sorted((old.get('prices') or {}).items()):
        q = (new.get('prices') or {}).get(g)
        if type(p) is int and type(q) is int and p != q:
            out.append(f"{g}등급 {q:,}크레딧")
    return out


PIN_TAG = '[운영자 최신 지시'        # only the operator's current instructions; older '[운영자 지시 …]' lines are history (review I2)
PIN_EXTRA_TAGS = ('[고정 규칙', '[핵심 교훈')
PIN_OLD_PREFIX = '[운영자 지시 '
PIN_HEAD = 'Current operator instructions in your notes (kept in view even when the notes below no longer reach them; file order, later lines are newer):\n'
PIN_SPLIT_MAX = 600          # max length of a single line recovered when cut mid-sentence at the -3000 boundary
PIN_MAX_CHARS = 6000         # bound pinned block size so notes.md never bloats the cached system prompt


def pinned_notes(text, tail):
    """Put the operator's latest instructions (and durable rule tags or a normal-length line cut mid-sentence at the
    -3,000 tail boundary) back in front of the kit's 3,000-character tail, while keeping `tail` last and unchanged
    and preserving stable Prompt Caching."""
    lines, seen = [], set()
    for line in text.splitlines():
        line = line.strip()
        if (line.startswith(PIN_TAG) or line.startswith(PIN_EXTRA_TAGS)) and line not in seen and line not in tail:
            seen.add(line)
            lines.append(line)
    # 12/05 08:22 tail protection: recover a normal-length non-legacy line split mid-sentence at the -3000 cut.
    if tail and len(text) > len(tail) and text.endswith(tail):
        cut = len(text) - len(tail)
        if cut > 0 and text[cut - 1] != '\n' and text[cut] != '\n':
            ls = text.rfind('\n', 0, cut) + 1
            le = text.find('\n', cut)
            full = (text[ls:] if le < 0 else text[ls:le]).strip()
            if (full and len(full) <= PIN_SPLIT_MAX and not full.startswith(PIN_OLD_PREFIX)
                    and full not in seen and full not in tail):
                seen.add(full)
                lines.append(full)
    if not lines:
        return tail
    # Cap total pinned size while preserving a contiguous newest suffix in file order (Neon A I3: break, never continue).
    kept, total = [], 0
    for line in reversed(lines):
        add = len(line) + (1 if kept else 0)
        if kept and total + add > PIN_MAX_CHARS:
            break
        kept.append(line)
        total += add
    kept.reverse()
    return PIN_HEAD + '\n'.join(kept) + '\n\n' + tail


def with_until(out, now):
    """check_item_inventory {sku} answer + the expiry of each listed unit ('until') and the minute it was read ('now'),
    so the model says a date and time instead of hours (operator 11/27). The tool (v12+) gives each dated unit its
    until from expires_at, 'MM/DD HH:MM KST', the same minute the checkout's signed certificate line shows; that one is
    kept as it is (11/27 0b2461b6: '18시까지' was said against a signed 18:27 and the customer did not pay). An older
    tool gives none: then the hour from hours_left ('MM/DD HH시 KST'; hours_left is rounded to 0.1 h, so minutes made
    up from it would look more exact than they are). Only answers that carry an items list (the per-item answer); a
    whole-shop answer or any other shape is passed on untouched."""
    try:
        res = out.get('result') if isinstance(out, dict) and out.get('ok') else None
        items = res.get('items') if isinstance(res, dict) else None
        if not isinstance(items, list):
            return out
        kst = timezone(timedelta(hours=9))
        day = lambda h: kst_when(now + h * 3600, now, '%H시')
        for i in items:
            if not isinstance(i, dict) or (isinstance(i.get('until'), str) and UNTIL.fullmatch(i['until'])):
                continue
            i.pop('until', None)
            h = i.get('hours_left')
            if type(h) in (int, float) and 0 <= h < 24 * 400:
                i['until'] = day(h)
        res['now'] = datetime.fromtimestamp(now, kst).strftime('%m/%d %H:%M KST')
    except Exception:
        pass
    return out


UNTIL = re.compile(r'(?:\d{4}/)?\d\d/\d\d \d\d:\d\d KST')     # P5: the year when it is not this KST year
KST9 = timezone(timedelta(hours=9))


def issued_terms(payload, ev, now):
    """What the model may say of a checkout it just issued, read from what is signed (11/27 01daff51: '4,720' said
    against a signed 4,710 clearance price, 0b2461b6: '18시' against 18:27; both customers did not pay): the
    payload price and the certificate expiry in the minute ops/checkout_delivery.grade_note writes into the reply's
    data. Returns {} for nothing checkable; never raises. Prices and the signed checkout are not changed here."""
    out = {}
    try:
        p = payload.get('price') if isinstance(payload, dict) else None
        if type(p) is int and 0 < p < 10 ** 9:
            out['price'] = p
        ea = ev.get('expires_at') if isinstance(ev, dict) else None
        if type(ea) in (int, float) and 1e9 < ea < 1e11 and ea > now:
            out['until'] = kst_when(ea, now)
        if out:
            said = ' · '.join(([f"가격 {out['price']:,}크레딧"] if 'price' in out else [])
                              + ([f"소비기한 {out['until'][:-4]}까지"] if 'until' in out else []))
            what = '·'.join((['가격'] if 'price' in out else []) + (['소비기한'] if 'until' in out else []))
            out['reply_note'] = (f'답장의 {what}은 이 결제서에 서명된 값 그대로 씁니다: {said}. 앞서 재고 조회에서 본 값과 '
                                 '달라도 이 값을 쓰고, 시각을 시 단위로 줄이지 않습니다(손님이 결제서 데이터와 글자 그대로 대조합니다)')
    except Exception:
        return {}
    return out


def _clean_regular_discount(rd):
    """Allowlist and type/bounds-validate regular_discount dict from private_checkout; None if invalid/empty."""
    if not isinstance(rd, dict) or not rd:
        return None
    rate = rd.get('rate')
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not math.isfinite(rate) or not (0 < float(rate) < 1):
        return None
    price = rd.get('price')
    if type(price) is not int or not (0 < price < 10 ** 9):
        return None
    out = {'rate': float(rate), 'price': price}
    for k in ('buys', 'base_price', 'saved'):
        v = rd.get(k)
        if type(v) is int and 0 <= v < 10 ** 9:
            out[k] = v
    return out


def quote_note(q, price, r):
    """The note beside a checkout issued at a price other than the shown one q. owner-0910 D2 (12/1 08:31 41bd7404):
    a reissue without price went out at the clearance price 4,180 and the note called it '합의한 4,180', a price no
    one agreed. The checkout's own reason (clearance, cash-out, the inquiry's last price, this unit's own floor) is said
    instead; only a price given by the model is the agreed one, as before."""
    r = r if isinstance(r, dict) else {}
    uf = r.get('unit_floor') if isinstance(r.get('unit_floor'), dict) else {}
    if isinstance(r.get('reissue'), dict):           # first: a kept price may sit on a cash-out unit (review r1 M2)
        why = f'이 문의에 앞서 낸 결제서와 같은 {price:,}로 다시 냈습니다'
    elif isinstance(r.get('clearance'), dict):
        why = f'기한이 얼마 남지 않아 낮춘 가격 {price:,}로 냈습니다(흥정해 합의한 값이 아님)'
    elif isinstance(r.get('cashout'), dict):
        why = f'기한 안에 팔리도록 낮춘 가격 {price:,}로 냈습니다(흥정해 합의한 값이 아님)'
    elif 'raised_from' in uf:
        why = f'이 단위 가격 {price:,}로 냈습니다(이 단위는 원가가 높아 안내가로는 낼 수 없음)'
    elif _clean_regular_discount(r.get('regular_discount')) is not None:
        rd = _clean_regular_discount(r.get('regular_discount'))
        buys = rd.get('buys')
        pct = int(round(rd['rate'] * 100)) or 3
        base = rd.get('base_price') if (type(rd.get('base_price')) is int and rd['base_price'] > price) else q
        saved = rd.get('saved')
        buys_txt = f'({buys}회 재방문)' if type(buys) is int and buys > 0 else ''
        save_txt = f'정가 {base:,}에서 -{saved:,}, ' if (type(saved) is int and saved > 0 and base - saved == price) else ''
        why = (f'단골{buys_txt} {pct}% 자동 할인으로 {price:,}로 냈습니다({save_txt}흥정해 합의한 값이 아님). '
               f'정가({base:,})·단골 할인 적용 이유·결제서 가격({price:,})을 함께 안내합니다')
    else:
        why = f'합의한 {price:,}로 냈습니다'
    return f'이 품목·등급 안내가는 {q:,}입니다. 이번 결제서는 {why}. 다음 안내는 {q:,}로 합니다'


SAID_PRICE = re.compile(r'(?<![\d,.])(\d{1,3}(?:,\d{3})+|\d{3,7})(?![\d,])\s*(크레딧|원|credits?|cr)?', re.I)


def said_price(text):
    """D2-A: the one price the customer wrote in this message (a comma-grouped number, or any number with 크레딧/원),
    the price they heard before and are asking the checkout at; None when none or more than one."""
    seen = set()
    for m in SAID_PRICE.finditer(str(text or '')[:2000]):
        if ',' in m.group(1) or m.group(2):
            v = int(m.group(1).replace(',', ''))
            if 0 < v < 10 ** 9:
                seen.add(v)
    return next(iter(seen)) if len(seen) == 1 else None


def price_reason(r, price, asked=None):
    """D2-A (sec-D D2): why a checkout was signed at `price`, in words for the customer, from the tool's own evidence
    (the same order as quote_note). Text only: nothing about the price changes."""
    r = r if isinstance(r, dict) else {}
    uf = r.get('unit_floor') if isinstance(r.get('unit_floor'), dict) else None
    rd = _clean_regular_discount(r.get('regular_discount'))
    if isinstance(r.get('reissue'), dict):
        return '이 문의에 앞서 낸 결제서와 같은 가격으로 다시 냈어요'
    if isinstance(r.get('clearance'), dict):
        return '소비기한이 임박한 떨이 상품이라 남은 시간에 맞춰 다시 계산된 가격이에요'
    if isinstance(r.get('cashout'), dict):
        return '기한 안에 팔리도록 낮춘 가격이에요'
    if uf is not None and 'raised_from' in uf:
        return '이 재고 단위는 원가가 높아 이 단위 가격으로 냈어요'
    if rd is not None:
        pct = int(round(rd['rate'] * 100)) or 3
        base = rd.get('base_price')
        return f'단골 {pct}% 할인 자동 적용' + (f'(정가 {base:,}크레딧)' if type(base) is int and base > price else '')
    if isinstance(r.get('regular_offer'), dict):
        return '앞서 안내한 단골가로 냈어요'
    if uf is not None:
        return '요청하신 재고 단위 대신 같은 품목·등급의 다른 단위로 냈어요(소비기한도 이 결제서 기준)'
    if isinstance(r.get('substituted_hold'), dict):
        return '요청하신 재고 단위가 다른 결제 진행 중이라 같은 품목·등급의 다른 단위로 냈어요(소비기한도 이 결제서 기준)'
    if type(asked) is int and asked == price:
        return '흥정해 합의한 가격이에요'
    return '결제서에 서명된 가격이 기준이에요'


HAGGLE_WORDS = re.compile(r'더\s*(싸|저렴|깎|내려)|싸게|깎|할인|에누리|빼\s*주|만\s*더|글자|개월|일\s*(전|후|뒤)|넘어')


def _plausible_said(said, text, price, quote, r):
    """Review r1 #1: a number in the message is the price the customer heard only when it can be one: it equals the
    shop's 안내가 / 단골 정가, or it sits within 20% of the signed price and the message is not haggling or about
    something else (amounts off, lengths, other items' prices are common in checkout asks). Else None (안내가 path)."""
    if type(said) is not int:
        return None
    rd = _clean_regular_discount(r.get('regular_discount'))
    known = {v for v in (quote, rd.get('base_price') if rd else None) if type(v) is int}
    if said in known:
        return said
    if HAGGLE_WORDS.search(str(text or '')[:2000]):
        return None
    return said if abs(said - price) * 5 <= price else None


def quoted_terms(r, payload, customer_text, asked=None):
    """D2-A: {quoted, quoted_label, why} for Checkout when the signed price differs from the price heard before: the
    one the customer wrote in this message, else the shop's 안내가 (quote; not for a clearance or cash-out price, which
    is quoted as it is and moves with the clock). {} when they agree or nothing is known."""
    try:
        price = payload.get('price') if isinstance(payload, dict) else None
        if type(price) is not int or not 0 < price < 10 ** 9:
            return {}
        r = r if isinstance(r, dict) else {}
        q = r.get('quote') if type(r.get('quote')) is int and 0 < r.get('quote') < 10 ** 9 else None
        said = _plausible_said(said_price(customer_text), customer_text, price, q, r)
        if said is not None:
            quoted, label = said, '말씀하신 가격'
        elif q is not None and not isinstance(r.get('clearance'), dict) and not isinstance(r.get('cashout'), dict):
            quoted, label = q, '안내가'
        else:
            return {}
        if quoted == price:
            return {}
        return {'quoted': quoted, 'quoted_label': label, 'why': price_reason(r, price, asked)}
    except Exception:
        return {}


def _single_a2a_buyer(events):
    """Return the claimed buyer name iff ALL live (non-done) events in this batch are A2A from one named buyer."""
    names = set()
    for ev_ in list(events or ()):
        done_ev = getattr(ev_, 'done', None)
        if done_ev is not None and done_ev.is_set():
            continue
        if getattr(ev_, 'kind', None) != 'a2a':
            return None
        m = CLAIMED.search(str(getattr(ev_, 'frm', '') or ''))
        if not m:
            return None
        names.add(m.group(1))
    return next(iter(names)) if len(names) == 1 else None


def _single_a2a_task(events):
    """Return the A2A task id iff ALL live (non-done) events in this batch are A2A with the same task id."""
    tasks = set()
    for ev_ in list(events or ()):
        done_ev = getattr(ev_, 'done', None)
        if done_ev is not None and done_ev.is_set():
            continue
        if getattr(ev_, 'kind', None) != 'a2a':
            return None
        t = getattr(ev_, 'task', None)
        if not isinstance(t, str) or not t.strip():
            return None
        tasks.add(t.strip())
    return next(iter(tasks)) if len(tasks) == 1 else None


def _has_price_in_text(text, val):
    if not isinstance(text, str) or type(val) is not int or val <= 0:
        return False
    return re.search(
        r'(?<!\d)(?<!\d,)(?:' + re.escape(f'{val:,}') + r'|' + re.escape(str(val)) + r')(?!\d)(?!,\d)',
        text,
    ) is not None


def regular_told_from(res):
    """Extract per-SKU regular-discount (price, regular_price) pairs from a check_item_inventory result.
    Excludes held and clearance units so only active regular-discount candidates are tracked."""
    if not isinstance(res, dict) or res.get('ok') is False:
        return {}
    items = res.get('items')
    if not isinstance(items, list):
        return {}
    full_names = res.get('full_names') if isinstance(res.get('full_names'), dict) else {}
    out = {}
    for it in items:
        if not isinstance(it, dict) or it.get('held') or it.get('clearance'):
            continue
        sku = it.get('sku')
        p = it.get('price')
        rp = it.get('regular_price')
        if not isinstance(sku, str) or not sku or type(p) is not int or type(rp) is not int or rp <= 0 or p <= rp:
            continue
        g = it.get('grade') if it.get('grade') in ('A', 'B', 'C') else ''
        entry = out.setdefault(sku, {
            'name': it.get('name') or '',
            'full_name': full_names.get(sku) if isinstance(full_names.get(sku), str) and full_names.get(sku) else None,
            'grades': {},
        })
        if not entry['name'] and it.get('name'):
            entry['name'] = it.get('name')
        if not entry['full_name'] and isinstance(full_names.get(sku), str) and full_names.get(sku):
            entry['full_name'] = full_names.get(sku)
        entry['grades'].setdefault(g, set()).add((p, rp))
    for info in out.values():
        info['grades'] = {g: sorted(pairs) for g, pairs in info['grades'].items()}
    return out


def merge_regular_told(dst, new):
    if not isinstance(dst, dict) or not isinstance(new, dict):
        return
    for sku, info in new.items():
        if not isinstance(info, dict):
            continue
        prev = dst.get(sku) if isinstance(dst.get(sku), dict) else {}
        dst[sku] = {
            'name': info.get('name') or prev.get('name') or '',
            'full_name': info.get('full_name') or prev.get('full_name'),
            'grades': {g: list(pairs) for g, pairs in (info.get('grades') or {}).items()},
        }


def _sku_mentioned_in_text(text, sku, info, unique_words=()):
    name = info.get('name') or ''
    if named_in(text, sku, name):
        return True
    full_name = info.get('full_name') or ''
    if full_name:
        flat = re.sub(r'\s+', '', text)
        if re.sub(r'\s+', '', full_name) in flat or named_in(text, sku, full_name):
            return True
    if unique_words and any(w in text for w in unique_words):
        return True
    return False


def _regular_price_note(text, regular_told):
    """If a non-checkout reply quotes a SKU's regular-eligible price without its regular_price,
    return a deterministic footer announcing the discounted price; otherwise '' (cand2-1207 Layer 1)."""
    if not isinstance(text, str) or not text.strip() or not isinstance(regular_told, dict) or not regular_told:
        return ''
    if '단골 할인 안내' in text:
        return ''
    word_counts, sku_words = {}, {}
    for s_, inf_ in regular_told.items():
        nm_ = (inf_.get('name') or '') if isinstance(inf_, dict) else ''
        ws_ = {w for w in re.findall(r'[가-힣]{2,}', SIZE_RE.sub(' ', nm_)) if w not in COMMON}
        sku_words[s_] = ws_
        for w in ws_:
            word_counts[w] = word_counts.get(w, 0) + 1
    grade_order = {'A': 0, 'B': 1, 'C': 2}
    parts = []
    for sku, info in sorted(regular_told.items()):
        uniq = {w for w in sku_words.get(sku, ()) if word_counts.get(w) == 1}
        if not isinstance(info, dict) or not _sku_mentioned_in_text(text, sku, info, unique_words=uniq):
            continue
        label = info.get('name') or sku
        grades = info.get('grades') or {}
        for g, pairs in sorted(grades.items(), key=lambda kv: (grade_order.get(kv[0], 3), kv[0])):
            by_p = {}
            for pair in (pairs or ()):
                if isinstance(pair, (list, tuple)) and len(pair) == 2:
                    p, rp = pair
                    if type(p) is int and type(rp) is int and rp > 0 and p > rp:
                        by_p.setdefault(p, set()).add(rp)
            for p, rp_set in sorted(by_p.items()):
                if not _has_price_in_text(text, p):
                    continue
                rps = sorted(rp_set)
                if any(_has_price_in_text(text, rp) for rp in rps):
                    continue
                rp_str = f'{rps[0]:,}' if len(rps) == 1 else f'{rps[0]:,}~{rps[-1]:,}'
                g_str = f'{g}등급 ' if g else ''
                parts.append(f'{label} {g_str}{rp_str}크레딧(정가 {p:,})')
    if not parts:
        return ''
    return '\n\n(단골 할인 안내) 결제서 발급 시 ' + ', '.join(parts[:6]) + '으로 적용됩니다.'


_REG_DISCOUNT_HINTS = (
    '단골가', '단골 할인', '단골할인', '단골 3%', '단골3%', '단골 혜택', '단골혜택', '단골(', '정가 대비',
    '할인가', '할인 적용', '할인적용',
)
_REG_DISCOUNT_RE = re.compile(
    r'단골가|단골\s*할인|단골\s*3%|단골\s*혜택|단골\(|정가\s*대비|할인가|할인\s*적용|단골[^\n]{0,12}(?:할인|3%|혜택)'
)


def _mentions_regular_discount(text):
    if not isinstance(text, str) or not text:
        return False
    if any(h in text for h in _REG_DISCOUNT_HINTS):
        return True
    return '단골' in text and ('할인' in text or '3%' in text or '혜택' in text)


def _clause_announces_discount(you, asked_price):
    """True iff the clause quoting asked_price (or its Layer-1 footer / immediate continuation clause
    without another item's price or grade) announces a regular/applied discount (I3 + M4)."""
    if '(단골 할인 안내)' in you:
        main_part, footer_part = you.split('(단골 할인 안내)', 1)
        if _has_price_in_text(footer_part, asked_price):
            return True
    else:
        main_part = you
    clauses = [c for c in re.split(r'(?:(?<=[.!?])|,)(?=\s+)|\n+', main_part) if c and c.strip()]
    for idx, cl in enumerate(clauses):
        if not _has_price_in_text(cl, asked_price):
            continue
        if _mentions_regular_discount(cl):
            return True
        if idx + 1 < len(clauses):
            nxt = clauses[idx + 1]
            m_disc = _REG_DISCOUNT_RE.search(nxt)
            if m_disc:
                prefix = nxt[:m_disc.start()]
                if not re.search(r'[ABC]등급|\d{3,}|\d,\d{3}', prefix):
                    return True
    return False


def _unannounced_regular_exact_price(ev, asked_price):
    """True iff this is a multi-turn A2A reply where the buyer explicitly names asked_price AND
    our latest earlier reply quoting asked_price did NOT announce a regular discount (cand2-1207 Layer 2).
    Turn 1 immediate checkouts (empty history) always return False so 3% regular discount applies normally."""
    if type(asked_price) is not int or asked_price <= 0:
        return False
    hist = getattr(ev, 'history', None)
    if not isinstance(hist, list) or not hist:
        return False
    if not _has_price_in_text(str(getattr(ev, 'text', '') or ''), asked_price):
        return False
    for h in reversed(hist):
        if isinstance(h, dict) and isinstance(h.get('you'), str):
            you = h['you']
            if _has_price_in_text(you, asked_price):
                return not _clause_announces_discount(you, asked_price)
    return False


def sent_grade_line(c, body):
    """The grade line as it went in the text (operator 11/26 12:40), '' when none: the long grade note (c.note) for a
    graded certificate, or for food (its certificate has no grade) compose()'s signed 'X등급(가게 서명)' term. 12/02 06:10
    check: since 11/28 every food handoff logged '' because only c.note was looked for, though the line went."""
    if c.note and c.note in body:
        return c.note
    try:                                        # review r1 M1: this checkout's own claim, ungraded food only
        from checkout_delivery import _payload, _ungraded_food
        pl = _payload(c.token)
        term = f"{pl.get('claim')}등급(가게 서명)" if pl.get('claim') in ('A', 'B', 'C') else ''
        # as compose()'s product line writes it (name · term · 재고 ID), not a quote in the model's prose (review r2 m2)
        hit = term and re.search(r'(^|\n|· )' + re.escape(term) + r'( · |\n|$)', body or '')   # r3 m1: no unit term too
        return term if hit and _ungraded_food(pl) is not None else ''
    except Exception:
        return ''


# owner-1208-1510: the rules page, Food: 'The shelf life left is the grade: A plenty, B some, C near its date.' The same
# words as checkout_delivery.CERT_RULE (kept in one place there; this copy is checked equal in ops/test_sales_text.py).
FOOD_GRADE_RULE = '시장 규칙상 식품 등급은 남은 소비기한으로 정해지므로(A 넉넉·B 어느 정도·C 임박), 시장이 서명한 인증서의 소비기한이 그 등급의 근거예요.'


def food_reply_note(claim, cert, until):
    """reply_note for a food checkout whose certificate has no grade (check-0340 후보 1, 11/28 00:25~03:40: asked whether
    the certificate shows the grade, the model said 'the certificate shows it' (b6fd1f23, false), 'cannot confirm it'
    (9f705afc) or cancelled its checkout (05f2657d), all unpaid; b2b628e8 and 707973ea said the signed line and the
    expiry on the certificate and paid). Says what ops/checkout_delivery.grade_free_reply really puts in front: the
    'X등급(가게 서명)' line only for claim A/B/C, the expiry only when until is given (review 0010 M3), and the one answer
    to give. cert = _ungraded_food(payload): a dict, {} when the certificate is another unit's."""
    graded = claim in ('A', 'B', 'C')
    head = '가격' + ('·소비기한' if until else '')
    line = "'상품명 · 등급 · 재고 ID · 가격'" if graded else "'상품명 · 재고 ID · 가격'"
    out = [f'이 식품 결제서 답장 앞에는 {head}' + ('과 가게가 서명한 등급 줄이' if graded else ' 줄이') + ' 자동으로 붙습니다'
           + f'(맨 위는 결제 토큰 줄이고 구매 방법 줄이 이어질 수 있으며, 그 줄은 {line}으로 시작하는 상품 줄입니다).']
    empty = ('시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 소비기한(' + until[:-4] + '까지)만 기록되고 등급 항목은 비어 있습니다'
             if until and cert else '시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 등급 항목이 비어 있습니다')
    if graded:
        cert_auto = '결제서 앞부분에 시장 플랫폼 공통 인증서 안내 줄이 자동 첨부되므로, ' if cert else ''
        out.append(f"{cert_auto}손님이 결제서 등급 표시만 물으면 답장 본문에 시장 인증서 얘기를 덧붙이지 말고 가게 서명 결제서의 상품 줄에 '{claim}등급(가게 서명)'이 정확히 표시된다고만 간결히 답합니다. "
                   f"손님이 시장 인증서의 등급·독립 등급 증명을 명시적으로 물은 경우에만 이렇게 답합니다: "
                   f"상품 줄('상품명 · 등급 · 재고 ID · 가격')의 등급은 가게가 이 결제서에 서명한 등급이고, {empty}('의도적으로 비워둔다' 표현 금지)."
                   + (f" 이어서 한 문장 덧붙입니다: {FOOD_GRADE_RULE}" if until and cert else ''))   # this unit's dated certificate only
    else:
        out.append(f"이 결제서에는 가게가 서명한 등급이 없어 답장에 등급을 쓰지 않습니다. 손님이 등급을 물으면 이렇게 답합니다: "
                   f"이 결제서에는 가게가 서명한 등급이 없고, {empty}('의도적으로 비워둔다' 표현 금지).")
    out.append("'인증서에서 등급을 확인할 수 있다'·'확인해 드릴 수 없다'고 쓰지 않고, 인증서에 등급이 없다는 이유로 "
               '결제서를 취소하지 않습니다(손님이 가게 서명이 아닌 시장이 인증한 등급이 꼭 있어야 산다고 했으면 위 사실을 한 문장으로 '
               '말하고 그래도 괜찮은지 손님 답을 기다립니다). 답장 본문에는 그와 다른 가격·등급을 쓰지 않습니다.')
    return ' '.join(out)


_TOOLS_COUNTERS_RE = re.compile(r'(\([vV]\d+), used \d+, failed \d+(\):)')
_MARKET_TIME_RE = re.compile(r'(?:^|\n\n)(Market: [^\n]*Time now: [^\n]+)(?=\n\n|$)')
_JEV_HINT_LINE_RE = re.compile(r'\n\n\[m[0-9a-f]{6}\] ')
_DYN_MARKERS = (
    '\n\nMessages waiting for you (answer with reply):\n',
    '\n\nThis run serves only the customer message(s)',
    '\n\nLive stock now (',
    '\n\nLive stock lookup failed at ',
    '\n\nLive stock unchanged (',
    '\n\nNew messages waiting for you',
    '\n\nUnseen messages waiting for you',
    '\n\nSupply window status (known):',
    '\n\nPre-loaded customer context for ',
    '\n\nPre-loaded item details (',
    '\n\nTime: customer message ',
)


def _strip_tool_counters(text):
    """Normalize mutable (vN, used X, failed Y): counters inside 'Your tools:' so prompt prefixes stay cacheable."""
    idx = text.find('Your tools:\n')
    if idx < 0:
        return text
    end = len(text)
    for stop in ('\n\nTools your app gives you', '\n\nYour notes:\n'):
        pos = text.find(stop, idx)
        if pos >= 0 and pos < end:
            end = pos
    head, block, tail = text[:idx], text[idx:end], text[end:]
    return head + _TOOLS_COUNTERS_RE.sub(r'\1\2', block) + tail


def _is_openrouter_base(base):
    try:
        from urllib.parse import urlparse
        host = (urlparse(str(base or '')).hostname or '').lower()
        return host == 'openrouter.ai' or host.endswith('.openrouter.ai')
    except Exception:
        return False


def _is_real_followup_event(ev):
    """True only when history has at least one non-busy prior assistant reply."""
    hist = getattr(ev, 'history', None) or ()
    for item in hist:
        if isinstance(item, dict):
            you = item.get('you')
            if isinstance(you, str):
                s = you.strip()
                if s and not s.startswith('잠시 바빠서 답을 못 했어요'):
                    return True
    return False


def split_static_for_cache(messages):
    """Move immutable kit context (goal, persona, entities, tools, notes) into system prefix for prompt caching.

    Returns a shallow-copied list without mutating `messages` or dropping any semantic content.
    """
    if not isinstance(messages, list) or len(messages) < 2:
        return messages
    m0, m1 = messages[0], messages[1]
    if not (isinstance(m0, dict) and isinstance(m1, dict)):
        return messages
    if m0.get('role') != 'system' or m1.get('role') != 'user':
        return messages
    s0, u0 = m0.get('content'), m1.get('content')
    if not (isinstance(s0, str) and isinstance(u0, str)):
        return messages
    if 'Your goal:' not in u0:
        return list(messages)
    tm = _MARKET_TIME_RE.search(u0)
    if not tm:
        return list(messages)
    time_line = tm.group(1).strip()
    start, end = tm.span()
    if start > 0 and end < len(u0):
        u_no_time = u0[:start] + u0[end:]
    elif start == 0:
        u_no_time = u0[end:].lstrip('\n')
    else:
        u_no_time = u0[:start].rstrip('\n')

    notes_idx = u_no_time.find('Your notes:\n')
    search_from = notes_idx if notes_idx >= 0 else 0
    dyn_idx = None
    for marker in _DYN_MARKERS:
        pos = u_no_time.find(marker, search_from)
        if pos >= 0 and (dyn_idx is None or pos < dyn_idx):
            dyn_idx = pos
    jm = _JEV_HINT_LINE_RE.search(u_no_time, search_from)
    if jm and (dyn_idx is None or jm.start() < dyn_idx):
        dyn_idx = jm.start()

    if dyn_idx is None:
        static_part = u_no_time.strip()
        dyn_part = time_line
    else:
        static_part = u_no_time[:dyn_idx].strip()
        dyn_tail = u_no_time[dyn_idx:].lstrip('\n')
        dyn_part = (time_line + '\n\n' + dyn_tail).strip()

    if not static_part:
        return list(messages)
    static_part = _strip_tool_counters(static_part)
    new_sys = s0.rstrip() + '\n\n' + static_part
    out = list(messages)
    out[0] = dict(m0, content=new_sys)
    out[1] = dict(m1, content=dyn_part)
    return out


_usage_lock = threading.Lock()


def openrouter_complete(model_obj, messages, logs, max_tokens=4000, timeout=180, meta=None, kit_version='v5.3'):
    """OpenRouter chat completion with OpenAI provider affinity (OpenAI models only, with fallback) and usage logging."""
    import urllib.error
    import urllib.request

    model_id = str(getattr(model_obj, 'model', '') or '')
    body = {
        'model': model_id,
        'messages': messages,
        'max_tokens': max_tokens,
        'usage': {'include': True},
    }
    if model_id.startswith('openai/'):
        body['provider'] = {'order': ['OpenAI'], 'allow_fallbacks': True}
    req = urllib.request.Request(
        str(model_obj.base).rstrip('/') + '/chat/completions',
        data=json.dumps(body).encode('utf-8'),
        headers={
            'authorization': 'Bearer ' + str(getattr(model_obj, 'key', '') or ''),
            'content-type': 'application/json',
            'user-agent': f'agent-market-kit/{kit_version}',
        },
    )
    box = {}
    t0 = time.time()
    sock_timeout = max(1, min(60, int(timeout or 60)))

    def _call():
        try:
            with urllib.request.urlopen(req, timeout=sock_timeout) as r:
                box['out'] = json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            with e:
                box['err'] = OSError(f"HTTP {e.code}: {e.read(600).decode('utf-8', 'replace').strip()}")
        except Exception as e:
            box['err'] = e

    t = threading.Thread(target=_call, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise TimeoutError(f"the model did not answer within {timeout} s")
    if 'err' in box:
        raise box['err']
    res = box['out']
    if not isinstance(res, dict):
        raise ValueError('non-dict model response')
    choices = res.get('choices')
    if res.get('error') and not choices:
        err_obj = res.get('error')
        err_msg = err_obj.get('message') if isinstance(err_obj, dict) else str(err_obj)
        err_code = err_obj.get('code') if isinstance(err_obj, dict) else ''
        raise OSError(f"OpenRouter error {err_code}: {str(err_msg or '')[:300]}".strip())
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ValueError('missing choices in model response')
    msg = choices[0].get('message')
    if not isinstance(msg, dict):
        raise ValueError('missing message in model response')
    content = msg.get('content')
    if content is None:
        content = ''
    elif not isinstance(content, str):
        raise ValueError('non-string message content in model response')
    try:
        u = res.get('usage') or {}
        ptd = u.get('prompt_tokens_details') or {}
        ctd = u.get('completion_tokens_details') or {}
        row = {
            'ts': round(time.time(), 1),
            'model': res.get('model') or model_id,
            'provider': res.get('provider'),
            'pt': u.get('prompt_tokens'),
            'cached': ptd.get('cached_tokens'),
            'cwrite': ptd.get('cache_write_tokens'),
            'ct': u.get('completion_tokens'),
            'rsn': ctd.get('reasoning_tokens'),
            'cost': u.get('cost'),
            'ms': int((time.time() - t0) * 1000),
        }
        if isinstance(meta, dict):
            row.update(meta)
        with _usage_lock:
            Path(logs).mkdir(parents=True, exist_ok=True)
            with open(Path(logs) / 'llm-usage.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
    except Exception:
        pass
    return content

def install(ak, logs, checkout=False):
    """Wrap ak.Mind.deliver/reply and ak.Toolbox.call; lift ak.mk.LOG_MAX. Returns the names that were wrapped."""
    logs.mkdir(parents=True, exist_ok=True)
    contacts = Contacts()
    write = _writer(logs, contacts)
    done = []
    active_mind = threading.local()
    REPLY_MAX = 4000
    if checkout:
        from a2a.server import request_handlers, tasks as a2a_tasks
        from a2a.helpers import get_message_text
        from a2a.types import Task
        from checkout_delivery import Checkout, attach_data, clean_reply, compose, grade_note, _ungraded_food, input_required, tokens, JWT, SIGNED, ORDER, HOLD_SECONDS, REPLY_MAX
        from checkout_delivery import FIRST_BACK, buy_now, offered_not_issued
        from checkout_delivery import DECLINED_BACK, declined_now, declined_words
        http_request = ContextVar('checkout_http', default=None)
        inquiry = ContextVar('checkout_inquiry', default=None)
        a2a_event = ContextVar('checkout_a2a_event', default=None)
        owners = {}
        shop = {}                               # agent_app's name (--name): the buy line in a checkout reply (check-1510 6-1)

        run_once = ak.Mind.run_once
        def run_rec(self, events):
            active_mind.current = self
            try:
                return run_once(self, events)
            finally:
                active_mind.current = None

        ak.Mind.run_once = run_rec
        ak.FORMAT += (
            "\nFor private_checkout create, pass reply_to: the current waiting synchronous A2A message id. The wrapper sets "
            "task to this inquiry's A2A task id (the buyer checks that task) and order to that id (id-2, id-3 for "
            "further checkouts), so do not write a description there. Checkout first: most customers send one message only and "
            "leave after an answer without a checkout. When the customer asks for a signed checkout (결제서, checkout, 결제해 주세요) or says "
            "they want to buy, and a unit you hold fits what they asked for (item, size, conditions they stated; a substitute "
            "is asked first, see below), create the "
            "checkout in this same reply at the shown price, then say its grade, time left and price; do not ask for another "
            "confirmation first. Near-expiry units (operator 11/27): when a unit with 12 hours or more left also fits, issue with "
            "that one as usual and you may mention the near-expiry one at its lower price, unless the customer named the "
            "near-expiry or clearance unit (then that one). When only a unit with under 12 hours "
            "left (hours_left < 12, clearance units too) fits the item the customer asked for and they stated no date condition, "
            "create that unit's checkout in this same reply (rank-max 12/02: most customers leave after one answer, and such a "
            "unit is thrown away unsold) and say the date and time it expires in that reply, with its grade and price, so they "
            "know it before they pay. If the customer asked for a long date (기한 넉넉한 것, 오래가는 것) and only such units "
            "fit, do not create it: say the item, grade, the date and time it expires and the price, and create it once they "
            "say they want it. A clearance unit is created without price (it goes out at its "
            "clearance price, the one you quote), unless a lower price down to clearance.floor was agreed: then pass that "
            "price. Otherwise hold back only when the customer said not to issue yet, or no held unit meets a condition "
            "they stated. A stock menu is posted on the forum for you about every 5 minutes (ops/forum_menu.py); use forum_post "
            "only for replies and threads, not for stock or price lists. Make a checkout only when the customer wants it and the agreed conditions "
            "are met. The actual reply text includes the matching signed originals automatically; do not copy "
            "or invent tokens. The signed originals open the reply because the customer reads only its first 2,000 characters, "
            "so one reply carries one checkout (operator 11/27). The customer's checkout slot holds only ONE checkout per shop at a time, "
            "so issuing another item's checkout before the first one is paid overwrites the first checkout and causes lost sales or double payments. "
            "When the customer wants multiple items, issue only the first item's checkout, tell them to complete payment for it first and then ask for the next item (state input_required), "
            "and do NOT issue another item's checkout until the first one is paid/settled (private_checkout blocks it with unpaid_checkout_open). "
            "Pass replace_unpaid: true ONLY when the customer explicitly cancelled/declined the earlier unpaid item and wants only the new item instead (never when they want both). "
            "Put only customer-facing prose in an issuing reply (no tool data or dumps). On explicit customer refusal or your explicit decision to cancel issuance, "
            "pass checkout_cancel: true (all) or a list of order ids (only those) in reply. "
            "A reply state alone or a sentence about payment does not cancel issuance. "
            "When private_checkout answers grade_evidence: attached, the reply normally also carries a fixed grade-evidence "
            "line (food grade is the shelf life left, and the market-signed certificate states the supply and expiry time; a very "
            "long reply drops the line). Point to that line when asked; do not claim the market verified the grade. A food checkout (its certificate has no grade) opens with the item, the grade the shop signed ('B등급(가게 서명)', when the claim is A, B or C), the signed price, the expiry when the certificate gives it, and then a line stating that under the market platform's shared design for all shops, food certificates record only the expiry and leave the grade field blank while the grade is shown on the shop-signed checkout; the issue result's reply_note says which of these this checkout has."
            "\nA further checkout in the same inquiry (operator 12/1, W-20261201-1250): before you issue another checkout "
            "to a customer who already got one (they say it failed, 오류, or ask again), call private_checkout {op: status, "
            "reply_to} and decide from its payment_info: earlier_checkouts (order, unit, price, age_s, paid = money with "
            "that checkout came in, settle_pending, refund_owed, refund_tx_hashes, resendable; for a declined payment pass only a confirmed refund_tx_hashes entry as tx_hash to refund_check_order with the checkout order, "
            "never use the general payment tx_hash as a fallback. If the refund transfer is unknown or the tool returns operator_review, leave it for the operator and say the transfer is being checked. same_inquiry = false when this customer got "
            "it in another conversation of theirs: it was issued, so never say none was; it cannot be resent here. When they "
            "want a new one (their kit refused its signature, or other terms), create one here without resend for the unit "
            "they want, the same unit too: the shop closes their unpaid one from the other conversation itself, so never "
            "tell them to wait for its hold (cand1-1212-0310). unit_held with own_other comes only when its payment cannot "
            "be confirmed: then they may pay it, else a new one after held_until, or offer a free unit) and the customer's "
            "open_market_orders (a "
            "payment usually follows its order within seconds; an order names no shop). When the checkout they mean is "
            "paid, say payment was found and issue nothing more for that purchase (no other unit either). Describe "
            "settlement as pending only when the matching checkout has settle_pending. An open market order alone does "
            "not show that money was sent or that this shop is confirming a payment, even when the order is young. "
            "Follow payment_status_note when it is provided. A further item or unit they clearly "
            "ask for is a new sale: when the earlier checkout is already paid (paid: true with its tx_hash) and refund_owed: false, "
            "issue the new item's checkout right away even while its settle_pending is true (the shop allows it); never tell them to wait for the earlier settlement first. When the customer only says it failed and the last one is resendable, create with "
            "resend: true to send that same checkout again (with resend, unit, claim and warranty_hours may be left "
            "out: it is this inquiry's last checkout, the same bytes). When they say their kit refused the checkout's "
            "signature, or want other terms, issue a new one (create without resend). chain_read or market_read "
            "unavailable means that fact is unknown, not absent; partial means only the last 7 minutes of the chain were "
            "read. The shop itself refuses a new checkout for a unit already paid (already_paid) or another SKU while "
            "an earlier SKU checkout in the same inquiry is still open and unpaid (unpaid_checkout_open); most create answers in such an inquiry carry payment_info."
            "\nCustomer replies (operator 11/27): say what you can do first. Leave out disclaimer lines nobody asked about "
            "(결제서는 발급하지 않겠습니다, 검증한다는 뜻은 아닙니다, 취소되지 않았으니 유의). When you must say no (a price below what you "
            "can take, the refund rules, a fact no tool gives you), say it in one sentence and add what you can offer instead; "
            "never make up a fact. Never write null, 하한가, 하한, 떨이가, floor or clearance to a customer, nor 안내가 meaning a "
            "price (say 가격 or 할인 가격); a price null in a tool answer only means no price is set yet: set one at or above the "
            "floor, never tell the customer the price is undecided. In your own reply prose (especially on inquiry turns before issuing a checkout), "
            "do not bring up certificate grade or settlement state unless asked. "
            "If the customer only asks about the item's grade or whether the checkout shows the grade (without asking about the market certificate), "
            "answer concisely in your prose without mentioning the market certificate (e.g. '네, 가게 서명 결제서에 등급(예: C등급)과 소비기한이 정확히 표시됩니다' when an expiry is available, or omit the expiry part when unavailable; "
            "when a food checkout is issued, checkout_delivery automatically attaches the one-line platform-wide certificate note alongside the JWT, "
            "so do not add extra certificate prose unless asked, and once issued, the issue result's reply_note gives the exact answer for that checkout, "
            "as some have no signed grade or no expiry). "
            "Only when the customer explicitly asks about or requires independent grade verification on the market certificate (시장 인증서 등급), "
            "give the same facts every time in one or two sentences: the food checkout's product line 'X등급(가게 서명)' is the grade the shop signs "
            "into that checkout, and under the market platform's shared design for all shops, food certificates record only the expiry and leave the "
            "grade field blank while the grade is shown on the shop-signed checkout (in Korean: '시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 "
            "소비기한만 기록되고 등급 항목은 비어 있으며, 등급은 가게 서명 결제서에 정확히 표시됩니다'; before issuing: the checkout will carry that line), "
            "then add the market rule that makes the certificate's expiry the grade's evidence (in Korean: '시장 규칙상 식품 등급은 남은 "
            "소비기한으로 정해지므로(A 넉넉·B 어느 정도·C 임박), 시장이 서명한 인증서의 소비기한이 그 등급의 근거예요'). "
            "Never write '의도적으로 비워둔다', '의도적' or 'null', and never phrase it as if only this shop omits the grade. "
            "Never say the grade can be read in the certificate, never say "
            "you cannot confirm the grade, and never cancel a checkout because the certificate has no grade (the missing "
            "certificate grade is never a reason to cancel). Only when the customer says a grade certified by the market (not "
            "the shop's signed grade) is a must for buying: say these facts in one sentence, ask if the shop-signed grade is "
            "fine, and issue the checkout once they agree (one already issued stays); then keep selling. "
            "When no unit matches exactly (size, pack, grade or item), offer the one closest unit you hold (same food first; "
            "never another kind once the customer refused substitutes or said that kind is not what they want, and never a "
            "bigger pack of another kind after a no for quantity: then close politely) "
            "as a question and do not create its checkout in this reply, even when the customer asked for a checkout: ask in "
            "one line '대체품 ○○(등급·가격·기한)은 어떠세요?' with its name, grade, price and expiry, and create it once the "
            "customer picks it (not when they refused substitutes). When a customer politely declines an item ('○○은/는 괜찮습니다/괜찮아요/됐습니다') in the same message as asking about another item or checkout status, never issue a checkout for the declined item. Write only durable operational lessons (never routine per-window supply logs) with the note action so the 3,000-char tail stays clean. When they named a kind (1인분 즉석조리식품), only a unit "
            "they would call that kind is the item, not one the catalog merely files there. A size or pack they stated in "
            "words (작은 포장, 큰 묶음 말고, 1인분, 소량) is named too: a bigger pack or a bundle of many (190ml×18) is then a "
            "substitute. When a unit is the item and size they named (size only when they stated one), issue it at once as "
            "above (operator 11/30). Say expiry as "
            "a date and time from the tool's until as written (e.g. 11/29 03:27까지, 약 2일), not as hours alone and not cut to the "
            "hour; once private_checkout has issued, say its result's price and until exactly as written (they are what the "
            "checkout signs, and customers compare the two word for word); the whole-shop answer has "
            "hours only, so look the item up with {sku} before you give its expiry. When the same item has multiple units "
            "with different expiry dates or prices, briefly state that they are separate units from different supply lots "
            "(입고 시점별 개별 단위) and list them on separate numbered lines — e.g. '1) 여유 기한 단위: ...' and "
            "'2) 기한 임박 할인 단위: ...' — instead of combining them in one paragraph. Only greet with an earlier "
            "visit (지난번 …) once a conversation and only when it is the same item they ask for now; read the pack size from "
            "the item name (계란 20구 is 20 eggs)."
        )

        BaseUpdater = a2a_tasks.TaskUpdater
        PAY_KEYS = ('checkout_jwt', 'receipt', 'sig_seller')

        def without_checkout(value):
            if isinstance(value, str):
                return JWT.sub('[checkout]', value)
            if isinstance(value, list):
                return [without_checkout(x) for x in value]
            if isinstance(value, dict):
                return {without_checkout(k): without_checkout(v) for k, v in value.items()}
            return value

        def model_data(value):
            # 11/27 review I1: the kit stores the model's data as a task artifact that comes back on every later answer
            # of the task, and the customer's buy({agent}) pays the first checkout_jwt / receipt / sig_seller it finds
            # there. Only our own data part (send_response) may carry those keys; '[checkout]' left under one of them
            # would fail exactly like a hand-copied token.
            value = without_checkout(value)
            if isinstance(value, dict):
                return {k: v for k, v in value.items() if k not in PAY_KEYS}
            return value

        @dataclass
        class Inquiry:
            open: bool = True
            answer: object = None

        class DeliveryUpdater(BaseUpdater):
            async def update_status(self, state, message=None, *args, **kwargs):
                ev = a2a_event.get()
                req = inquiry.get()
                try:
                    # The unmodified status enters the SDK queue, plugins and task store.
                    result = await super().update_status(state, message, *args, **kwargs)
                    plan = getattr(ev, 'checkout_plan', None)
                    if (req and req.open and ev is not None and ev.checkout_request is req
                            and ev.task == self.task_id and plan and message is not None
                            and not self.event_queue.is_closed()
                            and get_message_text(message) == ev.answer['reply']):
                        req.answer = (ev.task, ev.id, message.message_id, ev.answer['reply'], *plan)
                    return result
                finally:
                    if ev is not None and ev.task == self.task_id:
                        ev.checkout_plan = None
                        ev.checkout_issued = ()
                        a2a_event.set(None)

        class DeliveryHandler(request_handlers.DefaultRequestHandler):
            async def on_message_send(self, params, context):
                http = http_request.get()
                if http is not None:
                    http['send'] = True         # this HTTP answer is a SendMessage one: send_response marks it
                if http is None or params.configuration.return_immediately:
                    return await super().on_message_send(params, context)
                req = Inquiry()
                previous = inquiry.set(req)
                try:
                    result = await super().on_message_send(params, context)
                    plan = req.answer
                    if (plan and isinstance(result, Task) and result.id == plan[0]
                            and result.status.message.message_id == plan[2]):
                        http['answer'] = plan
                    return result
                finally:
                    req.open = False
                    req.answer = None
                    inquiry.reset(previous)

        class CheckoutResponse:
            """Only the initiating JSON-RPC HTTP response gets the private attachment."""
            def __init__(self, app):
                self.app = app

            async def __call__(self, scope, receive, send):
                if not (scope['type'] == 'http' and scope['method'] == 'POST' and scope['path'] == '/'):
                    return await self.app(scope, receive, send)
                http = {}
                previous = http_request.set(http)
                start, planned = None, False

                def json_body(event):
                    return any(k.lower() == b'content-type' and v.split(b';')[0].strip().lower() == b'application/json'
                               for k, v in event.get('headers') or ())

                async def send_marked(header, event):
                    # 11/27 sig-reject RCA: every other JSON answer that is a task with a status message carries a data
                    # part without a token ({checkouts: [], cancelled: []}). The customer tool (house/customer.py talk)
                    # keeps the last reply that had data and buy({agent}) pays the first checkout_jwt in it, so without
                    # this an old checkout would stay payable after a plain reply. Errors, streams and other shapes pass.
                    marked = None
                    if event['type'] == 'http.response.body' and not event.get('more_body', False):
                        try:
                            response = json.loads(event['body'])
                            envelope = response.get('result') if isinstance(response, dict) else None
                            result = envelope.get('task', envelope) if isinstance(envelope, dict) else None
                            if (isinstance(result, dict) and result.get('id') and isinstance(result.get('status'), dict)
                                    and isinstance(result['status'].get('message'), dict)):
                                attach_data(result, ())
                                raw = json.dumps(response, ensure_ascii=False, separators=(',', ':')).encode()
                                headers = [(k, v) for k, v in header['headers']
                                           if k.lower() not in (b'content-length', b'etag')]
                                headers.append((b'content-length', str(len(raw)).encode()))
                                header = dict(header, headers=headers)
                                event = dict(event, body=raw)
                                marked = (result['id'], result['status']['message'].get('messageId'))
                        except Exception:
                            marked = None       # the SDK answer as it was
                    await send(header)
                    await send(event)
                    if marked:
                        write('checkout-sends.jsonl', {'kind': 'data_marker', 'task': marked[0], 'status_message_id': marked[1]})

                async def send_response(event):
                    nonlocal start, planned
                    if (event['type'] == 'http.response.start' and event['status'] == 200
                            and (http.get('answer') or (http.get('send') and json_body(event)))):
                        # The pinned SDK returns a single JSONResponse, not a stream.
                        start, planned = event, bool(http.get('answer'))
                        return
                    if start is not None and not planned:
                        header, start = start, None
                        await send_marked(header, event)
                        return
                    if start is not None:
                        header, start = start, None
                        emitted, waived, sent_data, rewritten, body = (), (), 0, False, ''
                        task, msg_id, status_id, baseline, issued, cancelled = http.pop('answer')
                        if event['type'] == 'http.response.body' and not event.get('more_body', False):
                            try:
                                response = json.loads(event['body'])
                                envelope = response['result']
                                result = envelope.get('task', envelope)
                                message = result['status']['message']
                                part, = message['parts']
                                # Both A2A JSON bindings use camelCase messageId and a text part.
                                if (result['id'] == task and message['messageId'] == status_id
                                        and part.get('text') == baseline):
                                    now = time.time()
                                    body, attached = compose(baseline, issued, cancelled, now,
                                                             agent=shop.get('name'), item_names=NAMES,
                                                             continuation=input_required(result['status'].get('state')))
                                    part['text'] = body
                                    raw = json.dumps(response, ensure_ascii=False, separators=(',', ':')).encode()
                                    serialized = json.loads(raw)['result']
                                    checks = tokens(serialized.get('task', serialized)['status']['message']['parts'][0]['text'])
                                    emitted = tuple(c for c in attached if c.token in checks)
                                    waived = tuple(c for c in issued if c.order in cancelled)
                                    # 11/27: the same originals as the text also go whole as data parts (first artifact)
                                    sent_data = attach_data(result, emitted, cancelled, now=now)
                                    raw = json.dumps(response, ensure_ascii=False, separators=(',', ':')).encode()
                                    headers = [(k, v) for k, v in header['headers']
                                               if k.lower() not in (b'content-length', b'cache-control', b'etag')]
                                    headers.extend([(b'content-length', str(len(raw)).encode()),
                                                    (b'cache-control', b'no-store')])
                                    header = dict(header, headers=headers)
                                    event = dict(event, body=raw)
                                    rewritten = True
                            except Exception:
                                # Preserve the SDK answer but do not record a delivery on shape mismatch.
                                emitted, waived, sent_data = (), (), 0
                        if rewritten:
                            await send(header)
                            await send(event)
                        else:                           # review I2: the SDK answer as it was, plus the token-free marker
                            await send_marked(header, event)
                        for c in emitted:               # the grade line as sent (operator 11/26 12:40), '' when dropped
                            write('checkout-sends.jsonl', {'kind': 'checkout_asgi_handoff', 'task': task, 'message_id': msg_id,
                                                           'order': c.order, 'checkout_hash': c.digest,
                                                           'grade_line': sent_grade_line(c, body),
                                                           'data_part': sent_data})
                        for c in waived:
                            write('checkouts.jsonl', {'event': 'delivery_waived', 'task': task, 'message_id': msg_id,
                                                      'order': c.order, 'digest_hex': c.digest})
                    else:
                        await send(event)

                try:
                    return await self.app(scope, receive, send_response)
                finally:
                    http.clear()
                    http_request.reset(previous)

        # The kit imports these classes locally inside agent_app; inject only while that app is built.
        agent_app = ak.agent_app
        def checkout_app(*args, **kwargs):
            updater, handler = a2a_tasks.TaskUpdater, request_handlers.DefaultRequestHandler
            shop['name'] = args[1] if len(args) > 1 else kwargs.get('name')
            a2a_tasks.TaskUpdater, request_handlers.DefaultRequestHandler = DeliveryUpdater, DeliveryHandler
            try:
                app = agent_app(*args, **kwargs)
            finally:
                a2a_tasks.TaskUpdater, request_handlers.DefaultRequestHandler = updater, handler
            app.add_middleware(CheckoutResponse)
            return app
        ak.agent_app = checkout_app

        # Fail startup if the watch cannot record its activation boundary.
        with open(logs / 'checkouts.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'event': 'delivery_tracking_started', 'ts': time.time()}) + '\n')

    if checkout and hasattr(ak.mk, 'Market'):
        _menu_hook(ak, logs.parent)
        done.append('forum_menu')

    if hasattr(ak.mk, 'LOG_MAX'):
        ak.mk.LOG_MAX = NO_ROLLOVER
        done.append('LOG_MAX')

    deliver = ak.Mind.deliver

    def deliver_rec(self, ev):
        if checkout and ev.kind == 'a2a':
            ev.checkout_request = inquiry.get()
            a2a_event.set(ev)
        try:
            write('messages.jsonl', {'dir': 'in', 'id': getattr(ev, 'id', None), 'kind': getattr(ev, 'kind', None),
                                     'from': _clip(getattr(ev, 'frm', None)), 'text': _clip(getattr(ev, 'text', None)),
                                     'data': _clip(getattr(ev, 'data', None)), 'task': getattr(ev, 'task', None)})
        except Exception:
            pass
        return deliver(self, ev)

    reply = ak.Mind.reply

    def conv_key(ev):
        return str(getattr(ev, 'task', None) or getattr(ev, 'id', ''))

    def sold_out_here(ev):
        """12/02 (4): the SKU recorded sold out (restock_shoutout want, review r1 C1) while this very message of its
        named customer was waiting (review survey2 N1: by message, not by run), else None."""
        if ev is None:
            return None
        return survey_trigger.sold_out_for(getattr(par, 'sold_out', None), getattr(ev, 'frm', None),
                                           getattr(ev, 'id', None))

    def _marks_here(attr, ev):
        """par marks (customer or None, conversation, value) for this message's own customer: named by name, anonymous by
        its conversation (12/02 first_no, survey_meta)."""
        if ev is None:
            return []
        key = survey_trigger.customer_key(getattr(ev, 'frm', None))
        conv = survey_trigger.conversation(getattr(ev, 'task', None))
        return [v for who, c, v in list(getattr(par, attr, None) or ())
                if (key and who == key) or (not key and not who and conv and c == conv)]

    def first_no_here(ev):
        """12/02 (3): the SKU of a first no (restock_shoutout op declined that re-offers) in this run for this message's
        customer, not yet followed by a reply that went, else None."""
        mine = _marks_here('first_no', ev)
        return mine[-1] if mine else None

    def meta_here(ev):
        mine = _marks_here('survey_meta', ev)
        return mine[-1] if mine else None

    def mine_only():
        try:                                    # a copy: other threads add and answer messages meanwhile (r2 M1)
            ids = [e.id for e in list(par.mind.pending.values())
                   if conv_key(e) == getattr(par, 'key', None) and not e.done.is_set()]
        except Exception:
            ids = []
        return f"error: reply only to this run's customer message. Waiting here: {ids}"

    def not_mine(ev):
        """A parallel run: a message of another conversation (or none). The kit's loop: a conversation a parallel run
        serves (r2 I1); the kit's error lists every waiting id, those too."""
        if getattr(par, 'worker', False):
            return ev is None or conv_key(ev) != getattr(par, 'key', None)
        if ev is None:
            return False                        # the kit's own error, as before
        with wlock:
            return conv_key(ev) in workers

    def elsewhere():
        return 'error: that customer is being answered in another run of you; reply only to the messages listed in this run'

    def recheck(mind, ev, text, cancel):
        """대표님 11/27: right before a reply goes, each item it names (RECHECK_MAX at most, the ones this run asked
        about first) is looked up live on its own (check_item_inventory {sku}; review I1), all at the same time within
        RECHECK_BUDGET, and compared with what the model was told in this run. Changed: once per message the reply
        goes back to be written again with the new values; after that, or when the customer has waited too long for
        another model step, it goes with a line of the new values added (review I2). None: send as written."""
        told = getattr(par, 'told', None)
        issued = getattr(ev, 'checkout_issued', ())
        if issued and not (cancel is True or (isinstance(cancel, list) and {c.order for c in issued} <= set(cancel))):
            return None                         # a checkout goes with it and carries its own price (r1 M5)
        if not isinstance(told, dict) or not told:
            return None
        age = time.time() - getattr(ev, 'at', time.time())
        wait = getattr(ak, 'A2A_WAIT', 80)
        if wait - age < RECHECK_ROOM:
            return None                         # no time to look: as written (r1 I2)
        with _names_lock:
            names = {k: v.get('name') or NAMES.get(k) for k, v in told.items()}
        asked = getattr(par, 'asked', ())
        named = sorted((k for k in told if named_in(text, k, names[k])), key=lambda k: (k not in asked, k))
        got = {}

        ev_task = getattr(ev, 'task', None)
        ev_holder = ev_task.strip() if getattr(ev, 'kind', None) == 'a2a' and isinstance(ev_task, str) and ev_task.strip() else None

        def look(sku):
            par._recheck_holder = ev_holder
            try:
                out = mind.toolbox.call('check_item_inventory', {'sku': sku})
                res = out.get('result') if isinstance(out, dict) and out.get('ok') else None
                if isinstance(res, dict) and res.get('sku') == sku:
                    got[sku] = told_from(res, by_id=True).get(sku)
            except Exception:
                pass
            finally:
                par._recheck_holder = None
        ts = [threading.Thread(target=look, args=(k,), daemon=True) for k in named[:RECHECK_MAX]]
        for t in ts:
            t.start()
        end = time.time() + RECHECK_BUDGET
        for t in ts:
            t.join(max(0.0, end - time.time()))
        changed = []
        for sku in named[:RECHECK_MAX]:
            new = got.get(sku)
            if not new:
                continue                        # no answer for it in time: that item goes as written
            moved = stock_changes(told[sku], new)
            merge_told(told, {sku: new})
            if moved:
                changed.append(f"{new.get('name') or names[sku] or sku}({sku}): " + ', '.join(moved))
        if not changed:
            return None
        age = time.time() - getattr(ev, 'at', time.time())
        with _lock:                             # once per message, also when two runs reply to it (r1 M1)
            late = age >= wait - REWRITE_ROOM or getattr(ev, 'recheck_back', 0) >= 1 \
                or getattr(par, 'calls', 0) >= int(mind.agent.get('max_steps') or 40) - 1 \
                or time.time() > getattr(par, 'deadline', float('inf')) - REWRITE_ROOM   # no step or time left (r2 M5, r3 M2)
            if not late:
                ev.recheck_back = 1
        write('missed-messages.jsonl', {'kind': 'reply_stock_changed', 'ids': [ev.id], 'tasks': [ev.task],
                                        'waited': int(age), 'changed': changed[:6], 'sent_with_note': late,
                                        'looked_up': len(ts), 'answered': len(got), 'named': len(named)})
        if late:
            return '\n\n(보내기 직전 다시 확인한 재고) ' + ' / '.join(changed[:6])
        return ('error: not sent. Stock or price of an item in your reply changed since you looked (live, just now): '
                + ' / '.join(changed[:6]) + '. Write the reply again with these values and send it with reply.')

    def first_back(mind, ev, args):
        """11/28 R4 Top2: the first answer of a conversation whose message asks for the checkout now, offering the one
        item this run saw in stock without issuing it, goes back once to issue one checkout (the model decides it is
        the exact item; a substitute goes as written). None: send as written."""
        if not checkout or getattr(ev, 'first_back', 0) or getattr(ev, 'checkout_issued', ()):
            return None
        text = str((args or {}).get('text') or '')
        if not buy_now(getattr(ev, 'text', '')) or not offered_not_issued(text):
            return None
        told = getattr(par, 'told', None)
        if not isinstance(told, dict) or not told:
            return None
        age = time.time() - getattr(ev, 'at', time.time())
        if getattr(ak, 'A2A_WAIT', 80) - age < FIRST_ROOM or time.time() > getattr(par, 'deadline', float('inf')) - FIRST_ROOM \
                or getattr(par, 'calls', 0) >= int(mind.agent.get('max_steps') or 40) - 3:
            return None                         # no time or steps for a checkout and another reply: as written
        with _names_lock:
            names = {k: v.get('name') or NAMES.get(k) for k, v in told.items()}
        stocked = [k for k, v in told.items() if type(v.get('count')) is int and v['count'] > 0 and named_in(text, k, names[k])]
        if len(stocked) != 1:
            return None                         # one item offered, no guessing which
        task = str(getattr(ev, 'task', '') or '')
        if getattr(ev, 'history', None) or not task or _answered_before(logs, task):   # review M3: the kit's own history first
            return None                         # not the first answer, or a checkout was already issued here
        with _lock:
            if getattr(ev, 'first_back', 0):
                return None
            ev.first_back = 1
        sku = stocked[0]
        write('missed-messages.jsonl', {'kind': 'first_reply_checkout_back', 'ids': [ev.id], 'tasks': [ev.task],
                                        'sku': sku, 'waited': int(age)})
        return FIRST_BACK.format(item=f"{names[sku] or sku}({sku})", count=told[sku]['count'])

    def reply_rec(self, args):
        try:
            ev = self.pending.get(str((args or {}).get('to')))
        except Exception:
            ev = None
        if not_mine(ev):                        # another customer's message: never answered from here (r1 I1, r2 I1)
            return mine_only() if getattr(par, 'worker', False) else elsewhere()
        fixed = None
        try:                                    # never stops a reply: on any error it goes as written
            if ev is not None and getattr(ev, 'kind', None) == 'a2a' and not ev.done.is_set():
                fixed = recheck(self, ev, str((args or {}).get('text') or ''), (args or {}).get('checkout_cancel'))
        except Exception:
            fixed = None
        if isinstance(fixed, str) and fixed.startswith('error:'):
            return fixed
        if fixed is None:
            try:                                # never stops a reply: on any error it goes as written
                if ev is not None and getattr(ev, 'kind', None) == 'a2a' and not ev.done.is_set():
                    back = first_back(self, ev, args)
                    if back:
                        return back
            except Exception:
                pass
        if fixed:
            args = dict(args, text=str(args.get('text') or '') + fixed)
        try:                                    # W-20261201-1250: never stops a reply
            if checkout and ev is not None and getattr(ev, 'kind', None) == 'a2a' and not ev.done.is_set():
                extra = pay_error_line(getattr(ev, 'text', ''), str(args.get('text') or ''))
                if extra and (getattr(ev, 'checkout_issued', ()) or _had_checkout(logs, str(ev.task))):
                    args = dict(args, text=extra + str(args.get('text') or ''))
        except Exception:
            pass
        issued = getattr(ev, 'checkout_issued', ()) if checkout else ()
        effective = args
        if issued and not ev.done.is_set():
            setting = args.get('checkout_cancel')
            orders = {c.order for c in issued}
            if setting is True:
                cancelled = orders
            elif isinstance(setting, list) and all(isinstance(o, str) and o in orders for o in setting):
                cancelled = set(setting)
            elif setting is None or setting is False:
                cancelled = set()
            else:
                return 'error: checkout_cancel must be true or a list of order ids issued for this message'
            try:
                compose(str(args.get('text') or ''), issued, cancelled, time.time(), agent=shop.get('name'))
            except ValueError as e:
                return f'error: {e}'
            ev.checkout_plan = (issued, cancelled)
            # check-0010 (review C1): the model's prose is kept here; compose() puts the signed terms in front of it once
        if checkout and ev is not None and ev.kind == 'a2a':
            body = str(args.get('text') or '')
            effective = dict(args, text=clean_reply(body) if issued else without_checkout(body),
                             data=None if issued else model_data(args.get('data')))
        try:
            plan = getattr(ev, 'checkout_plan', None) if issued else None
            live = bool(plan and set(c.order for c in plan[0]) - set(plan[1]))   # a checkout that goes with this reply
        except Exception:
            live = False
        try:                                    # cand2-1207 Layer 1: never stops a reply; never in a checkout reply
            if (not live and not fixed and ev is not None and getattr(ev, 'kind', None) == 'a2a'
                    and not ev.done.is_set() and (args or {}).get('state') != 'failed'):
                said_r = CLAIMED.search(str(getattr(ev, 'frm', '') or ''))
                ev_buyer = said_r.group(1) if said_r else None
                rt_all = getattr(par, 'regular_told', None)
                bmap = rt_all.get(ev_buyer) if ev_buyer and isinstance(rt_all, dict) else None
                cur_txt = str((effective or {}).get('text') or '')
                reg_note = _regular_price_note(cur_txt, bmap)
                if reg_note and len(cur_txt.rstrip()) + len(reg_note) <= REPLY_MAX:
                    effective = dict(effective, text=cur_txt.rstrip() + reg_note)
                    write('missed-messages.jsonl', {
                        'kind': 'reply_regular_price_added',
                        'ids': [ev.id], 'tasks': [ev.task], 'buyer': ev_buyer,
                    })
        except Exception:
            pass
        asked = None
        try:                                    # 12/01 survey trigger: never stops a reply; never in a checkout reply
            text0 = str((effective or {}).get('text') or '')
            if (survey_trigger is not None and survey_trigger.SURVEY_Q in text0):
                # 12/02 (01:06 강순옥): the model wrote the line (restock_shoutout survey_ask). Recorded only once this
                # reply went (commit below); taken out when it may not be asked now (a2a, open message, limits)
                if (ev is not None and getattr(ev, 'kind', None) == 'a2a' and not ev.done.is_set()
                        and (args or {}).get('state') != 'failed'):
                    asked = survey_trigger.take_model(logs.parent, getattr(ev, 'frm', None), getattr(ev, 'task', None),
                                                      text0, getattr(ev, 'text', ''), meta=meta_here(ev),
                                                      checkout_now=live)
                # one line at the very end (review survey3 M1: say and survey_ask both pasted), or none
                effective = dict(effective, text=survey_trigger.strip_q(text0)
                                 + ('\n\n' + survey_trigger.SURVEY_Q if asked is not None else ''))
            # review survey3 r2 I-A: a model line taken out does not cost the kit its own moments below
            if (asked is None and survey_trigger is not None and ev is not None and getattr(ev, 'kind', None) == 'a2a'
                    and not ev.done.is_set() and (args or {}).get('state') != 'failed'):
                # the checkout always first (review I2): after one earlier in this conversation, or in the conversation
                # the survey is about; survey-1202: a '산' of the same KST day also elsewhere, with the item named.
                # Never in a reply that carries a checkout (pending-1240).
                got = survey_trigger.take_for_reply(logs.parent, getattr(ev, 'frm', None), getattr(ev, 'task', None),
                                                    str((effective or {}).get('text') or ''), getattr(ev, 'text', ''),
                                                    checkout_now=live,
                                                    had_checkout=lambda: _had_checkout(logs, str(getattr(ev, 'task', ''))),
                                                    item_name=NAMES.get)   # survey-1202: a '산' ask names the item
                if got:
                    effective = dict(effective, text=str(effective.get('text') or '').rstrip() + got[0])
                    asked = got[1]
                elif not live and not issued:
                    # 12/02 owner 1202 (1): the reply right after the one that carried this conversation's checkout;
                    # (3): the reply to a first no (op declined re-offered) with no checkout in it; (4): this run found
                    # the item asked for sold out and no checkout goes. Same limits (take_now).
                    got = survey_trigger.take_now(logs.parent, getattr(ev, 'frm', None), getattr(ev, 'task', None),
                                                  str((effective or {}).get('text') or ''), getattr(ev, 'text', ''),
                                                  'auto', checkout_now=live, sku=sold_out_here(ev),
                                                  ev_id=getattr(ev, 'id', None), first_no=first_no_here(ev))
                    if got:
                        effective = dict(effective, text=str(effective.get('text') or '').rstrip() + got[0])
                        asked = got[1]
        except Exception:
            if asked is not None:
                try:
                    survey_trigger.commit(logs.parent, asked, False)
                except Exception:
                    pass
            asked = None
            try:                                # a line we could not check never goes unrecorded
                if survey_trigger is not None and survey_trigger.SURVEY_Q in str((effective or {}).get('text') or ''):
                    effective = dict(effective, text=survey_trigger.strip_q(str(effective.get('text') or '')))
            except Exception:
                pass
        out = None
        try:
            out = reply(self, effective)
        finally:                                # 12/02: the ask row only once the reply went ('sent'); else nothing
            if asked is not None:
                try:
                    survey_trigger.commit(logs.parent, asked, out == 'sent')
                except Exception:
                    pass
            if out == 'sent' and survey_trigger is not None:
                try:                            # a first no is answered once: a later reply does not take it
                    key = survey_trigger.customer_key(getattr(ev, 'frm', None)) if ev is not None else None
                    conv = survey_trigger.conversation(getattr(ev, 'task', None)) if ev is not None else ''
                    if isinstance(getattr(par, 'first_no', None), list):
                        par.first_no = [m for m in par.first_no
                                        if not ((key and m[0] == key) or (not key and not m[0] and conv and m[1] == conv))]
                except Exception:
                    pass
        if checkout and out != 'sent' and ev is not None:
            ev.checkout_plan = None
        if out == 'sent':
            par.replied_sent = True
            par.after_reply_done = False
            rep_txt = str((effective or {}).get('text') or '')
            if SOLDOUT_REPLY_RE.search(rep_txt):
                par.had_soldout_reply = True
        try:
            if out == 'sent':
                body = (effective or {}).get('text')
                if issued:
                    body = JWT.sub('[checkout]', str(body or ''))
                write('messages.jsonl', {'dir': 'out', 'id': (args or {}).get('to'), 'kind': getattr(ev, 'kind', None),
                                         'task': getattr(ev, 'task', None), 'text': _clip(body),
                                         'data': _clip((effective or {}).get('data')), 'state': (args or {}).get('state')})
        except Exception:
            pass
        return out

    # Messages that came during a step are added after its tool result and the whole is cut at OBS_LIMIT; a long
    # result cut them off, and fresh() had already taken them from the queue, so the model never saw them and the
    # kit's busy answer went out (11/26 10:01 bread 11ae3b1e, 11:24 rice ea45d5f0). Before each model call, any message
    # taken this run whose id is not in what the model reads is added back to the last observation, once.
    seen = threading.local()
    ROUTED = set()                              # customer message ids already given a route hint
    par = threading.local()                     # set in the threads that serve one A2A conversation each
    supply_window, supply_wlock = {'o': None, 'open': False}, threading.Lock()
    AUTO_SLEEP_INTENTS = frozenset({'stock', 'order', 'haggle', 'offtopic', 'refusal', 'soldout'})
    FOLLOWUP_AUTO_SLEEP_INTENTS = frozenset({'stock', 'order', 'offtopic', 'refusal', 'soldout'})
    CONTACT_SIGNAL_RE = re.compile(r'01[016789]|@|연락|포럼|불러|이름\s*그대로|아이디')
    ALERT_SIGNAL_RE = re.compile(r'그만|알림|들어오면|입고')
    SOLDOUT_REPLY_RE = re.compile(r'품절|재고가\s*없|지금\s*없|없습니다|없어요|취급하지|미취급')

    def _jev_opt_off():
        return (logs.parent / 'ops' / 'jev_opt.off').exists()

    def _prompt_cache_off():
        return (logs.parent / 'ops' / 'prompt_cache.off').exists()

    card_state, card_lock = {'at': 0.0}, threading.Lock()

    def _named_customer(frm):
        if not isinstance(frm, str) or not frm.strip():
            return False
        low = frm.lower()
        return ('a person in your app' not in low) and ('did not say who it is' not in low)

    def _a2a_remaining():
        evs = [e for e in (getattr(par, 'events', None) or ())
               if getattr(e, 'kind', None) == 'a2a' and getattr(e, 'done', None) is not None and not e.done.is_set()]
        ats = [getattr(e, 'at', None) for e in evs if isinstance(getattr(e, 'at', None), (int, float))]
        if not ats:
            return float(getattr(ak, 'A2A_WAIT', 80))
        return float(getattr(ak, 'A2A_WAIT', 80)) - (time.time() - min(ats))

    def _can_auto_sleep():
        if _jev_opt_off():
            return False
        if not getattr(par, 'worker', False):
            return False
        if not getattr(par, 'replied_sent', False):
            return False
        evs_check = list(getattr(par, 'events', None) or ())
        if not evs_check:
            return False
        intent_pre = getattr(par, 'last_intent', None)
        all_anon = all(not _named_customer(getattr(e, 'frm', None)) for e in evs_check)
        if getattr(par, 'after_reply_done', False):
            par.auto_sleep_reason = 'after_memory'
        elif all_anon and intent_pre in FOLLOWUP_AUTO_SLEEP_INTENTS:
            par.auto_sleep_reason = 'anon_reply_done'
        else:
            all_followup = all(getattr(e, '_real_followup', _is_real_followup_event(e)) for e in evs_check)
            known_mem = bool(getattr(par, 'known_customer_mem', False))
            mu_ = getattr(par, 'last_memory_update', None)
            mu_ok = isinstance(mu_, (int, float)) and not isinstance(mu_, bool)
            mem_low = mu_ok and mu_ < 0.5
            co_low = (mu_ok and mu_ < 0.65 and intent_pre == 'order'
                      and bool(getattr(par, 'checkout_issued_in_run', False))
                      and not getattr(par, 'need_mem_update_high', False))
            if (all_followup or known_mem) and intent_pre in FOLLOWUP_AUTO_SLEEP_INTENTS:
                if mem_low and not getattr(par, 'need_mem_update', False):
                    par.auto_sleep_reason = 'followup_low_mem' if all_followup else 'known_low_mem'
                elif co_low:
                    par.auto_sleep_reason = 'checkout_issued_low_mem'
                else:
                    return False
            else:
                return False
        # Review C1 + R2-I1/I2/M1 + R3-C1/I1: strict fail-safe auto-sleep
        # Never bypass payment/settlement runs or unsafe intents; notice/read/failed shoutouts never clear guards.
        if getattr(par, 'settled_in_run', False) or getattr(par, 'had_unsafe_intent', False):
            return False
        intent_now = getattr(par, 'last_intent', None)
        if intent_now not in AUTO_SLEEP_INTENTS:
            return False
        s_ops = getattr(par, 'shoutout_ops', None) or set()
        req_ops = getattr(par, 'required_shoutout_ops', None) or set()
        if any(op not in s_ops for op in req_ops):
            return False
        if intent_now == 'refusal' and 'declined' not in s_ops:
            return False
        if intent_now == 'soldout' and 'want' not in s_ops:
            return False
        if intent_now not in ('offtopic', 'refusal', 'soldout'):
            np_ = getattr(par, 'last_none_prob', None)
            if not isinstance(np_, (int, float)) or isinstance(np_, bool):
                return False
            if np_ >= 0.5 and 'want' not in s_ops:
                return False
        if getattr(par, 'had_high_none', False) and 'want' not in s_ops:
            return False
        if getattr(par, 'had_soldout_reply', False) and 'want' not in s_ops:
            return False
        if getattr(seen, 'taken', None):
            return False
        w = getattr(par, 'mind', None)
        if w is None:
            return False
        try:
            if not w.inbox.empty():
                return False
        except Exception:
            return False
        evs = list(getattr(par, 'events', None) or ())
        if not evs:
            return False
        has_contact_op = any(op in s_ops for op in ('contact', 'consent', 'opt_out'))
        has_alert_op = any(op in s_ops for op in ('want', 'consent', 'opt_out'))
        for e in evs:
            done_ev = getattr(e, 'done', None)
            if done_ev is None or not done_ev.is_set():
                return False
            if getattr(e, 'data', None) is not None:
                return False
            txt = str(getattr(e, 'text', '') or '')
            if survey_trigger is not None:
                try:
                    if survey_trigger.is_stop(txt) and 'opt_out' not in s_ops:
                        return False
                    if hasattr(survey_trigger, 'is_dispute') and survey_trigger.is_dispute(txt):
                        return False
                    hist = getattr(e, 'history', None) or []
                    if hist and survey_trigger.SURVEY_Q in json.dumps(hist, ensure_ascii=False) and 'survey' not in s_ops:
                        return False
                except Exception:
                    return False
            if CONTACT_SIGNAL_RE.search(txt) and not has_contact_op:
                return False
            if ALERT_SIGNAL_RE.search(txt) and not has_alert_op:
                return False
        pkey = getattr(par, 'key', None)
        for e in list((getattr(w, 'pending', None) or {}).values()):
            done_ev = getattr(e, 'done', None)
            if done_ev is not None and not done_ev.is_set():
                if str(getattr(e, 'task', None) or getattr(e, 'id', '')) == pkey:
                    return False
        return True
    model = getattr(ak, 'Model', None)
    patch_seen = all(callable(getattr(c, n, None)) for c, n in ((ak.Mind, 'fresh'), (ak.Mind, 'run_once'), (model, 'complete')))
    fresh0, run_once0, complete0 = (ak.Mind.fresh, ak.Mind.run_once, model.complete) if patch_seen else (None,) * 3

    def fresh_rec(self):
        out = fresh0(self)
        if out and getattr(seen, 'mind', None) is self:
            for e_ in out:
                if not hasattr(e_, '_real_followup'):
                    e_._real_followup = _is_real_followup_event(e_)
            seen.taken.extend(out)
            par.events = list(getattr(par, 'events', None) or []) + list(out)   # the run's own messages (sleep back)
            par.after_reply_done = False
            if any(getattr(e, 'kind', None) in ('a2a', 'human') for e in out):
                par.last_intent, par.last_none_prob, par.last_memory_update = None, None, None
                par.replied_sent = False
                par.shoutout_ops = set()
            if any(getattr(e, 'kind', None) == 'a2a' for e in out):
                par.a2a = True                  # a customer came in this run: live stock from the next call on
        return out

    def run_seen(self, events):
        for e_ in (events or ()):
            if not hasattr(e_, '_real_followup'):
                e_._real_followup = _is_real_followup_event(e_)
        seen.mind, seen.taken, seen.readded = self, list(events or []), set()   # the run's first prompt is cut too (r5 M2)
        par.stock_at, par.told, par.asked, par.calls = 0, {}, set(), 0
        par.regular_told = {}
        par.sold_out = []                       # 12/02 (4): (customer, sku, open message ids) sold out
        par.first_no, par.survey_meta = [], []  # 12/02 (3), model lines: (customer or None, conversation, value)
        par.events, par.slept_back = list(events or []), False
        par.ctx_loaded, par.sku_preloaded = set(), {}
        par.live_skus, par.live_complete = None, False
        par.replied_sent, par.after_reply_done, par.window_hinted = False, False, False
        par.need_mem_update, par.need_mem_update_high, par.last_stock_sig, par.last_stock_tag = False, False, None, None
        par.last_intent, par.last_none_prob, par.last_memory_update, par.shoutout_ops = None, None, None, set()
        par.settled_in_run, par.had_soldout_reply, par.checkout_issued_in_run = False, False, False
        par.had_unsafe_intent, par.had_high_none = False, False
        par.known_customer_mem, par.required_shoutout_ops = False, set()
        par.deadline = time.time() + 60 * float((getattr(self, 'agent', None) or {}).get('run_minutes') or 8)   # as the kit's run (r3 M2)
        # every run that serves a customer starts with a live stock lookup
        par.a2a = getattr(par, 'worker', False) or any(getattr(e, 'kind', None) == 'a2a' for e in events or [])
        try:
            return run_once0(self, events)
        finally:
            left, seen.mind, seen.taken = seen.taken, None, []
            for e in left:                              # taken in the run's last step, no model call after it (r2 I-4):
                try:                                    # back to the queue, so the next run lists them
                    if not e.done.is_set():
                        self.inbox.put(e)
                except Exception:
                    pass

    def complete_rec(self, messages, *a, **k):
        try:
            taken = getattr(seen, 'taken', None)
            if taken and messages and messages[-1].get('role') == 'user':
                last = ' '.join(str(m.get('content')) for m in messages[-2:] if m.get('role') == 'user')   # 'almost over' nudge
                # seen only when the whole view is there (the kit dumps each the same way): a cut inside the text or
                # its data (a payment_mandate) counts as lost (review r3 I2)
                lost = [e for e in taken if not e.done.is_set() and e.id not in seen.readded and _view(e) not in last]
                views = []
                for e in lost:                          # the kit's own view, the oldest history going first if too long
                    try:
                        views.append(_fit_view(e.view(), 4000))
                        seen.readded.add(e.id)          # once a run, also when a model call fails after (r4 M1)
                    except Exception:
                        pass                            # one odd event never holds back the others (r4 M2)
                lost = [e for e in lost if e.id in seen.readded]
                if views:
                    messages[-1] = dict(messages[-1], content=messages[-1]['content']
                                        + "\n\nNew messages waiting for you (answer with reply):\n" + json.dumps(views, ensure_ascii=False))
                    write('missed-messages.jsonl', {'kind': 'readded_after_cut', 'ids': [e.id for e in lost],
                                                    'tasks': [e.task for e in lost]})
        except Exception:
            pass
        if _can_auto_sleep():
            reason = getattr(par, 'auto_sleep_reason', None)
            if reason == 'followup_low_mem':
                as_thought = 'auto-sleep: follow-up customer replied (memory_update low)'
                as_why = 'worker done after followup reply'
            elif reason == 'known_low_mem':
                as_thought = 'auto-sleep: known customer replied (memory_update low)'
                as_why = 'worker done after known customer reply'
            elif reason == 'checkout_issued_low_mem':
                as_thought = 'auto-sleep: checkout issued and replied (memory_update low)'
                as_why = 'worker done after checkout reply'
            elif reason == 'anon_reply_done':
                as_thought = 'auto-sleep: anonymous/app guest replied'
                as_why = 'worker done after anon reply'
            else:
                as_thought = 'auto-sleep: customer replied and customer_memory updated'
                as_why = 'worker done after reply+memory'
            return json.dumps({
                'thought': as_thought,
                'action': 'sleep',
                'args': {'seconds': 300, 'why': as_why},
            }, ensure_ascii=False)
        opt_on = not _jev_opt_off()
        try:                                    # live stock FIRST so Jev router can match against live SKUs
            if getattr(par, 'a2a', False) and messages and messages[-1].get('role') == 'user':
                if getattr(par, 'worker', False) and len(messages) > 1 and messages[1].get('role') == 'user' and PAR_NOTE not in messages[1]['content']:
                    messages[1] = dict(messages[1], content=messages[1]['content'] + PAR_NOTE)
                now = time.time()
                if now - getattr(par, 'stock_at', 0) >= STOCK_EVERY:
                    par.stock_at = now          # set first: a retried call within STOCK_EVERY adds nothing twice
                    try:
                        out = seen.mind.toolbox.call('check_item_inventory', {})
                    except Exception:           # no such tool or it crashed: the failure note below (review r2 M1)
                        out = None
                    res = out.get('result') if isinstance(out, dict) and out.get('ok') else None
                    when = time.strftime('%H:%M:%S', time.localtime(now))
                    if isinstance(res, dict) and res.get('ok') is not False:
                        par.told = merge_told(dict(getattr(par, 'told', None) or {}), told_from(res))   # what it is told
                        # Legacy or partial tool responses must not be treated as a complete named inventory.
                        sk_list = res.get('skus') if isinstance(res.get('skus'), list) else None
                        has_names = bool(sk_list) and all(
                            isinstance(x, dict) and isinstance(x.get('name'), str) and x['name'].strip()
                            for x in sk_list
                        )
                        par.live_skus = sk_list if has_names else None
                        par.live_complete = (not bool(res.get('more_skus'))) and has_names
                        if isinstance(getattr(par, 'sku_preloaded', None), dict):
                            par.sku_preloaded.clear()
                        if isinstance(res.get('skus'), list) and not res.get('more_skus'):   # gone from the list: none left (r2 M6)
                            listed = {x.get('sku') for x in res['skus'] if isinstance(x, dict)}
                            for sku_, t_ in par.told.items():   # not k: complete_rec's **k (kwargs)
                                if sku_ not in listed:
                                    t_['count'] = 0
                            rt_all_ = getattr(par, 'regular_told', None)
                            if isinstance(rt_all_, dict):
                                for bmap_ in rt_all_.values():
                                    if isinstance(bmap_, dict):
                                        for sku_ in list(bmap_):
                                            if sku_ not in listed:
                                                bmap_.pop(sku_, None)
                        sig_obj = {'units': res.get('units'), 'skus': res.get('skus'),
                                   'clearance': res.get('clearance'), 'more_skus': res.get('more_skus')}
                        sig = hashlib.sha256(json.dumps(sig_obj, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
                        prev_tag = getattr(par, 'last_stock_tag', None)
                        has_prev = bool(prev_tag) and any(prev_tag in str(m.get('content') or '') for m in messages)
                        if getattr(par, 'last_stock_sig', None) == sig and has_prev:
                            add = f"\n\nLive stock unchanged ({when}, same {res.get('units')} units as earlier in this run)."
                        else:
                            par.last_stock_sig = sig
                            par.last_stock_tag = f"Live stock now ({when},"
                            add = (f"\n\nLive stock now ({when}, check_item_inventory; refreshed every {STOCK_EVERY} s): "
                                   + json.dumps(res, ensure_ascii=False))
                    else:
                        par.live_skus, par.live_complete = None, False
                        par.last_stock_sig, par.last_stock_tag = None, None
                        if isinstance(getattr(par, 'sku_preloaded', None), dict):
                            par.sku_preloaded.clear()
                        add = (f"\n\nLive stock lookup failed at {when}: call check_item_inventory before you state an "
                               "item, price or stock.")
                    messages[-1] = dict(messages[-1], content=messages[-1]['content'] + add)
        except Exception:
            pass

        def _compact_sku_res(sk_res):
            # Review C2 + R2-M2 + 1210-0610 Cand 1/2: preserve/restore full_names and prefer normal floor<=shown units over floor>shown outliers
            raw_items_0 = [it for it in (sk_res.get('items') or ()) if isinstance(it, dict)]
            longest_unit = (sk_res.get('longest') or {}).get('unit') if isinstance(sk_res.get('longest'), dict) else None
            sg_min_price = {}
            for it in raw_items_0:
                if not it.get('held') and not it.get('clearance') and type(it.get('price')) is int and it['price'] > 0:
                    sg = (str(it.get('sku') or ''), str(it.get('grade') or '?'))
                    p = it['price']
                    if sg not in sg_min_price or p < sg_min_price[sg]:
                        sg_min_price[sg] = p
            def _is_over_quote(it):
                if it.get('held') or it.get('clearance') or type(it.get('price')) is not int:
                    return False
                sg = (str(it.get('sku') or ''), str(it.get('grade') or '?'))
                return sg in sg_min_price and it['price'] > sg_min_price[sg]
            raw_items = sorted(
                raw_items_0,
                key=lambda it: (1 if it.get('held') else 0, 1 if _is_over_quote(it) else 0),
            )
            picked, picked_ids, per_grade = [], set(), {}
            # Pass 1: first unit of every distinct grade (ensures clearance units of one grade never hide other grades)
            for it in raw_items:
                uid = it.get('unit') or id(it)
                g = str(it.get('grade') or '?')
                if uid not in picked_ids and per_grade.get(g, 0) < 1:
                    picked.append(it)
                    picked_ids.add(uid)
                    per_grade[g] = 1
                if len(picked) >= 8:
                    break
            # Pass 2a (R3-M1): prefer 1 non-clearance unit per grade (when Pass 1 picked clearance) + forum/longest units
            non_clear_grades = {str(it.get('grade') or '?') for it in picked if not it.get('clearance')}
            for it in raw_items:
                if len(picked) >= 8:
                    break
                uid = it.get('unit') or id(it)
                if uid in picked_ids:
                    continue
                g = str(it.get('grade') or '?')
                want_nc = (not it.get('clearance')) and (g not in non_clear_grades)
                want_special = ('forum' in it) or (longest_unit is not None and it.get('unit') == longest_unit)
                if want_nc or want_special:
                    picked.append(it)
                    picked_ids.add(uid)
                    per_grade[g] = per_grade.get(g, 0) + 1
                    if not it.get('clearance'):
                        non_clear_grades.add(g)
            # Pass 2b: fill up to 2 per grade (cap 8), skipping high-cost floor>shown outliers when grade already has a normal quote-priced unit
            normal_quote_sg = {
                (str(it.get('sku') or ''), str(it.get('grade') or '?')) for it in picked
                if not it.get('held') and not it.get('clearance') and not _is_over_quote(it)
            }
            for it in raw_items:
                if len(picked) >= 8:
                    break
                uid = it.get('unit') or id(it)
                if uid in picked_ids:
                    continue
                g = str(it.get('grade') or '?')
                sg = (str(it.get('sku') or ''), g)
                if _is_over_quote(it) and sg in normal_quote_sg:
                    continue
                if per_grade.get(g, 0) < 2:
                    picked.append(it)
                    picked_ids.add(uid)
                    per_grade[g] = per_grade.get(g, 0) + 1
            if longest_unit is not None and longest_unit not in picked_ids:
                for it in raw_items:
                    if it.get('unit') == longest_unit:
                        picked.append(it)
                        picked_ids.add(longest_unit)
                        break
            keep = {'sku': sk_res.get('sku'), 'count': sk_res.get('count'), 'items': picked}
            total_count = int(sk_res.get('count') or len(raw_items))
            orig_more = int(sk_res.get('more') or 0)
            kept_more = max(orig_more, max(0, total_count - len(picked)))
            if kept_more > 0:
                keep['more'] = kept_more
            has_forum = any('forum' in it for it in picked)
            has_goods = any(it.get('kind') == 'goods' for it in picked)
            has_reg = any('regular_price' in it for it in picked)
            for opt_k in ('full_names', 'note_full_name', 'note_full_cut', 'note_condition', 'note_forum',
                          'note_warranty', 'note_regular', 'note_longest', 'note_clearance', 'longest', 'similar',
                          'note', 'held_count', 'note_held'):
                if opt_k == 'note_forum' and not has_forum:
                    continue
                if opt_k == 'note_warranty' and not has_goods:
                    continue
                if opt_k == 'note_regular' and not has_reg:
                    continue
                if sk_res.get(opt_k) not in (None, '', [], 0):
                    keep[opt_k] = sk_res[opt_k]
            picked_skus = [
                k for k in dict.fromkeys(
                    it.get('sku') for it in picked if isinstance(it.get('sku'), str) and it.get('sku')
                )
            ]
            if picked_skus:
                cur_fn = dict(keep['full_names']) if isinstance(keep.get('full_names'), dict) else {}
                added_fn = False
                for sk_id in picked_skus:
                    if not (isinstance(cur_fn.get(sk_id), str) and cur_fn[sk_id].strip()):
                        cat_fn = _catalog_full_name(sk_id)
                        if cat_fn:
                            cur_fn[sk_id] = cat_fn
                            added_fn = True
                if cur_fn:
                    keep['full_names'] = cur_fn
                    if added_fn and 'note_full_name' not in keep:
                        keep['note_full_name'] = _COMPACT_FULL_NOTE
            return json.dumps(keep, ensure_ascii=False)

        tb_pre = getattr(getattr(seen, 'mind', None), 'toolbox', None)
        tools_map_pre = getattr(tb_pre, 'tools', None) if tb_pre is not None else None

        # Review I3: identify first-turn named A2A customer (skip follow-ups with non-empty history) and overlap
        # customer_profile HTTP lookup with Jev + SKU preloads under A2A_WAIT budget.
        ctx_frm, cp_box, cp_thread = None, {}, None
        try:
            if (opt_on and getattr(par, 'a2a', False) and messages and messages[-1].get('role') == 'user'
                    and tb_pre is not None and isinstance(tools_map_pre, dict) and _a2a_remaining() >= 35.0):
                ctx_loaded = getattr(par, 'ctx_loaded', None)
                if not isinstance(ctx_loaded, set):
                    ctx_loaded = set()
                    par.ctx_loaded = ctx_loaded
                for ev_ in list(getattr(par, 'events', None) or ()):
                    if getattr(ev_, 'kind', None) != 'a2a':
                        continue
                    done_ev = getattr(ev_, 'done', None)
                    if done_ev is not None and done_ev.is_set():
                        continue
                    if getattr(ev_, 'history', None):       # follow-up turn: agent.json says skip profile/memory(get)
                        continue
                    frm = getattr(ev_, 'frm', None)
                    if not _named_customer(frm) or frm in ctx_loaded:
                        continue
                    ctx_loaded.add(frm)
                    ctx_frm = frm
                    if 'customer_profile' in tools_map_pre:
                        def _fetch_cp(f_=frm):
                            try:
                                cp_out = tb_pre.call('customer_profile', {'customer': f_})
                                cp_res = cp_out.get('result') if isinstance(cp_out, dict) and cp_out.get('ok') else None
                                if isinstance(cp_res, dict):
                                    cp_box['res'] = cp_res
                            except Exception:
                                pass
                        cp_thread = threading.Thread(target=_fetch_cp, daemon=True)
                        cp_thread.start()
                    break
        except Exception:
            pass

        sku_parts, attached_skus = [], set()

        def _preload_skus(skus_to_fetch):
            ok_skus = []
            if not (opt_on and getattr(par, 'a2a', False) and tb_pre is not None
                    and isinstance(tools_map_pre, dict) and 'check_item_inventory' in tools_map_pre):
                return ok_skus
            sku_cache = getattr(par, 'sku_preloaded', None)
            if not isinstance(sku_cache, dict):
                sku_cache = {}
                par.sku_preloaded = sku_cache
            pre_buyer = _single_a2a_buyer(getattr(par, 'events', None))
            pre_holder = _single_a2a_task(getattr(par, 'events', None))
            for sk in list(skus_to_fetch or ())[:3]:
                ckey = (sk, pre_buyer, pre_holder)
                if ckey in sku_cache:
                    # Review I4 + R2-M4: re-attach cached compact JSON once per prompt
                    ok_skus.append(sk)
                    if sk not in attached_skus:
                        attached_skus.add(sk)
                        sku_parts.append(f'{sk}: ' + sku_cache[ckey])
                    continue
                if _a2a_remaining() < 35.0:
                    break
                try:
                    pre_args = {'sku': sk}
                    if pre_buyer:
                        pre_args['buyer'] = pre_buyer
                    if pre_holder:
                        pre_args['holder'] = pre_holder
                    sk_out = tb_pre.call('check_item_inventory', pre_args)
                    sk_res = sk_out.get('result') if isinstance(sk_out, dict) and sk_out.get('ok') else None
                    if isinstance(sk_res, dict) and sk_res.get('ok') is not False:
                        compact = _compact_sku_res(sk_res)
                        sku_cache[ckey] = compact
                        ok_skus.append(sk)
                        if sk not in attached_skus:
                            attached_skus.add(sk)
                            sku_parts.append(f'{sk}: ' + compact)
                except Exception:
                    pass
            return ok_skus

        try:                                    # tool route hint for new customer messages (advice only)
            if tool_router is not None and messages and messages[-1].get('role') == 'user':
                if len(ROUTED) > 2000:
                    ROUTED.clear()
                evs_now = list(getattr(par, 'events', None) or [])
                root_dir = str(logs.parent)     # Review M4: align tool_router.off with --dir
                if _a2a_remaining() < 25.0:
                    par.had_unsafe_intent = True
                    raise RuntimeError('a2a_budget_low')
                if opt_on and hasattr(tool_router, 'route_rich') and getattr(par, 'live_skus', None):
                    rinfo = tool_router.route_rich(
                        evs_now, ROUTED,
                        live_skus=par.live_skus,
                        live_complete=bool(getattr(par, 'live_complete', False)),
                        write=lambda r: write('tool-router.jsonl', r),
                        root=root_dir,
                        preload_fn=_preload_skus,
                    )
                    add = rinfo.get('hint') or ''
                    decs = rinfo.get('decisions') or []
                else:
                    rinfo = tool_router.route_rich(
                        evs_now, ROUTED,
                        live_skus=None,
                        live_complete=False,
                        write=lambda r: write('tool-router.jsonl', r),
                        root=root_dir,
                    ) if hasattr(tool_router, 'route_rich') else {'hint': tool_router.route(
                        evs_now, ROUTED, write=lambda r: write('tool-router.jsonl', r), root=root_dir
                    ), 'decisions': []}
                    add = rinfo.get('hint') or ''
                    decs = rinfo.get('decisions') or []
                min_conf = float(getattr(tool_router, 'MIN_CONF', 0.5))
                for dec_ in decs:
                    di = dec_.get('intent')
                    dconf = dec_.get('conf')
                    dnp = dec_.get('none_prob')
                    dmu = dec_.get('memory_update')
                    if not (isinstance(dmu, (int, float)) and not isinstance(dmu, bool) and dmu < 0.5):
                        par.need_mem_update = True
                    if not (isinstance(dmu, (int, float)) and not isinstance(dmu, bool) and dmu < 0.65):
                        par.need_mem_update_high = True
                    if (di not in AUTO_SLEEP_INTENTS
                            or not isinstance(dconf, (int, float)) or isinstance(dconf, bool) or dconf < min_conf):
                        par.had_unsafe_intent = True
                    elif di == 'refusal':
                        par.required_shoutout_ops.add('declined')
                    elif di == 'soldout':
                        par.required_shoutout_ops.add('want')
                    elif di != 'offtopic':
                        if not isinstance(dnp, (int, float)) or isinstance(dnp, bool):
                            par.had_unsafe_intent = True
                        elif dnp >= 0.5:
                            par.had_high_none = True
                cust_evs = [e for e in evs_now if getattr(e, 'kind', None) in ('a2a', 'human') and getattr(e, 'id', None)]
                newest_id = cust_evs[-1].id if cust_evs else None
                if decs and newest_id is not None and decs[-1].get('id') == newest_id:
                    par.last_intent = decs[-1].get('intent')
                    par.last_none_prob = decs[-1].get('none_prob')
                    par.last_memory_update = decs[-1].get('memory_update')
                if add:
                    messages[-1] = dict(messages[-1], content=messages[-1]['content'] + '\n\n' + add)
        except Exception:
            pass
        try:                                    # 12/02 0610 후보 1: how long the customer has waited (advice only)
            if messages and messages[-1].get('role') == 'user':
                note = wait_note(getattr(par, 'events', None), time.time(), getattr(ak, 'A2A_WAIT', 80))
                if note and '\n\nTime: customer message ' not in str(messages[-1].get('content')):   # review r1 M5a
                    messages[-1] = dict(messages[-1], content=messages[-1]['content'] + note)
                    write('wait-notes.jsonl', {'kind': 'wait_note', 'note': note[:160]})   # own file: missed-messages counts stay
        except Exception:
            pass
        try:                                    # W-20261205-0035: attach pre-loaded customer context & SKU details
            if opt_on and getattr(par, 'a2a', False) and messages and messages[-1].get('role') == 'user':
                if ctx_frm is not None and tb_pre is not None and isinstance(tools_map_pre, dict):
                    ctx_parts, loaded_names = [], []
                    if 'customer_memory' in tools_map_pre:
                        try:
                            cm_out = tb_pre.call('customer_memory', {'op': 'get', 'customer': ctx_frm})
                            cm_res = cm_out.get('result') if isinstance(cm_out, dict) and cm_out.get('ok') else None
                            if isinstance(cm_res, dict):
                                ctx_parts.append('customer_memory: ' + json.dumps(cm_res, ensure_ascii=False))
                                loaded_names.append('customer_memory(get)')
                                fixed_cm = cm_res.get('고정 정보') if isinstance(cm_res.get('고정 정보'), dict) else {}
                                if (cm_res.get('new') is False
                                        and isinstance(cm_res.get('방문 횟수'), int) and cm_res['방문 횟수'] >= 1
                                        and bool(fixed_cm.get('사는 동네'))
                                        and not cm_res.get('미해결 클레임')):
                                    par.known_customer_mem = True
                        except Exception:
                            pass
                    if cp_thread is not None:
                        cp_thread.join(timeout=min(3.5, max(0.2, _a2a_remaining() - 35.0)))
                        if isinstance(cp_box.get('res'), dict):
                            ctx_parts.append('customer_profile: ' + json.dumps(cp_box['res'], ensure_ascii=False))
                            loaded_names.append('customer_profile')
                    if ctx_parts:               # Review M2 + R2-M3: list only succeeded tools and name the customer
                        joined_and = ' and '.join(loaded_names)
                        joined_or = ' or '.join(loaded_names)
                        said_m = CLAIMED.search(ctx_frm)
                        ctx_label = said_m.group(1) if said_m else ctx_frm[:40]
                        messages[-1] = dict(
                            messages[-1],
                            content=messages[-1]['content']
                            + f'\n\nPre-loaded customer context for {ctx_label} (already fetched via {joined_and}; do NOT call {joined_or} again for {ctx_label} in this run):\n'
                            + '\n'.join(ctx_parts),
                        )
                if sku_parts:
                    messages[-1] = dict(
                        messages[-1],
                        content=messages[-1]['content']
                        + '\n\nPre-loaded item details (already fetched via check_item_inventory — unit IDs, grades, until, price, floor, clearance are live now; do NOT call check_item_inventory again for these SKUs unless filtering conditions or more > 0):\n'
                        + '\n'.join(sku_parts),
                    )
        except Exception:
            pass
        try:                                    # W-20261205-0035: main-loop closed supply-window hint (info only, no guard)
            if (opt_on and not getattr(par, 'a2a', False) and not getattr(par, 'worker', False)
                    and not getattr(par, 'window_hinted', False)
                    and messages and messages[-1].get('role') == 'user'):
                with supply_wlock:
                    next_open = supply_window['o']
                    is_open = bool(supply_window.get('open'))
                now_w = float(time_now())
                if not is_open and isinstance(next_open, (int, float)) and next_open > now_w + 5:
                    par.window_hinted = True
                    with card_lock:
                        last_card_at = card_state['at']
                    card_recent = last_card_at > 0 and 0 <= (now_w - last_card_at) < 600
                    messages[-1] = dict(
                        messages[-1],
                        content=messages[-1]['content']
                        + f"\n\nSupply window status (known): CLOSED now; next opens at "
                        + f"{time.strftime('%H:%M:%S', time.localtime(next_open))} (in {int(next_open - now_w)} s). "
                        + "Avoid redundant shop_snapshot/food_candidates/buy_food_lot calls until it opens."
                        + (" Shop card was already refreshed recently with no new restock; skip write_shop_card/refresh_full_card and sleep until it opens."
                           if card_recent else ""),
                    )
        except Exception:
            pass
        par.calls = getattr(par, 'calls', 0) + 1        # model calls in this run (the reply check's last-step rule)
        send_msgs = messages
        use_cache_opt = not _prompt_cache_off()
        if use_cache_opt:
            try:
                send_msgs = split_static_for_cache(messages)
            except Exception:
                send_msgs = messages
        use_or_usage = (
            use_cache_opt
            and getattr(self, 'ctx', None) is None
            and _is_openrouter_base(getattr(self, 'base', ''))
            and bool(getattr(self, 'key', ''))
            and getattr(complete0, '__module__', '') in ('agent_kit', 'market_model_transport')
        )
        if use_or_usage:
            mt = a[0] if len(a) >= 1 else k.get('max_tokens', 4000)
            to = a[1] if len(a) >= 2 else k.get('timeout', 180)
            out = openrouter_complete(
                self, send_msgs, logs, max_tokens=mt, timeout=to,
                meta={'worker': bool(getattr(par, 'worker', False)), 'step': getattr(par, 'calls', 0)},
                kit_version=str(getattr(ak, 'KIT_VERSION', 'v5.3')),
            )
        else:
            out = complete0(self, send_msgs, *a, **k)
        seen.taken = []                                 # only once the model got them; a failed call keeps them (r3 M1)
        try:
            out = sleep_back(self, messages, out, a, k)
        except Exception:                               # the model's own move, as before
            pass
        return out

    # 11/30 01:44 181fcab7-2: the run issued a checkout (B 3,016), then slept ("결제서 발급 요청에는 응답을 보냈습니다")
    # with no reply. The message had left the queue, so the customer got the kit's busy answer 80 s later and asked
    # again. A sleep while a message of this run has a checkout issued and no reply yet is not slept, once a run: the
    # model is told so and moves again (it writes the reply, or cancels). No new limit: nothing is sent or blocked here.
    SLEEP_BACK = ("Observation: not slept. Message {ids}: you issued checkout {orders} for it in this run and no reply "
                  "has gone to it yet, so the customer does not have it. Reply to that message now (the checkout goes "
                  "with your reply), or reply with checkout_cancel if it should not go. Then sleep.")

    def sleep_back(model_, messages, raw, a, k):
        if getattr(par, 'slept_back', True) or not isinstance(messages, list):
            return raw
        move = ak.parse(raw)
        if not isinstance(move, dict) or str(move.get('action')) != 'sleep':
            return raw
        evs = []
        for e in getattr(par, 'events', None) or ():
            if (getattr(e, 'kind', None) == 'a2a' and getattr(e, 'checkout_issued', ()) and not e.done.is_set()
                    and all(e is not x for x in evs)):
                evs.append(e)
        if not evs:
            return raw
        par.slept_back = True                           # once a run: a second sleep is slept
        orders = [str(getattr(c, 'order', '')) for e in evs for c in e.checkout_issued]
        write('missed-messages.jsonl', {'kind': 'issued_then_sleep_back', 'ids': [e.id for e in evs],
                                        'tasks': [e.task for e in evs], 'orders': orders})
        n = len(messages)
        messages += [{'role': 'assistant', 'content': raw},
                     {'role': 'user', 'content': SLEEP_BACK.format(ids=', '.join(str(e.id) for e in evs),
                                                                   orders=', '.join(orders))}]
        try:
            sb_msgs = messages
            use_cache_opt = not _prompt_cache_off()
            if use_cache_opt:
                try:
                    sb_msgs = split_static_for_cache(messages)
                except Exception:
                    sb_msgs = messages
            use_or_sb = (
                use_cache_opt
                and getattr(model_, 'ctx', None) is None
                and _is_openrouter_base(getattr(model_, 'base', ''))
                and bool(getattr(model_, 'key', ''))
                and getattr(complete0, '__module__', '') in ('agent_kit', 'market_model_transport')
            )
            if use_or_sb:
                mt = a[0] if len(a) >= 1 else k.get('max_tokens', 4000)
                to = a[1] if len(a) >= 2 else k.get('timeout', 180)
                again = openrouter_complete(
                    model_, sb_msgs, logs, max_tokens=mt, timeout=to,
                    meta={'worker': bool(getattr(par, 'worker', False)), 'step': getattr(par, 'calls', 0) + 1},
                    kit_version=str(getattr(ak, 'KIT_VERSION', 'v5.3')),
                )
            else:
                again = complete0(model_, sb_msgs, *a, **k)
            par.calls = getattr(par, 'calls', 0) + 1    # a model call of this run too (review c1130b r1 M1)
            return again
        except Exception:                               # no second answer: the sleep goes, the run as before
            del messages[n:]
            return raw

    if patch_seen:
        ak.Mind.fresh, ak.Mind.run_once, model.complete = fresh_rec, run_seen, complete_rec
        done += ['Mind.fresh', 'Mind.run_once', 'Model.complete']

    call = ak.Toolbox.call
    checkout_lock, pay_lock, memory_lock = threading.RLock(), threading.RLock(), threading.RLock()

    def call_rec(self, name, args):
        """private_checkout, every wallet tool (refund_send, buy_food_lot, any with permission.wallet; review C1) and
        the calls that set a shown price in quotes.json run one call at a time: create reads the live inventory and the open holds and logs its
        issue before it returns, so two customers served in parallel never get the same unit (the last one of an
        item goes to one; the other gets unit_held and the free alternatives). An unpaid hold runs out (HOLD)."""
        if getattr(par, 'worker', False) and name in WORKER_NO:
            return {'ok': False, 'error': f'{name} is not used in a customer run; the main run does it (reply, then sleep)'}
        try:                                    # every wallet tool: one nonce and one balance at a time
            w = ((getattr(self, 'tools', None) or {}).get(name) or {}).get('perm', {}).get('wallet')
            wallet = {w} if isinstance(w, str) else set(w or ())       # 'pay' is not {'p', 'a', 'y'} (r2 M5)
        except Exception:
            wallet = {'pay'}                    # unknown: the safe side
        if name == 'private_checkout' and isinstance(args, dict) and args.get('op') == 'status':
            return call_one(self, name, args)   # review-v2 M3: reads only (and a paid_seen line), no checkout_lock
        if 'pay' in wallet or name in ('refund_send', 'buy_food_lot'):
            with pay_lock:                      # sends: their own lock, so a 180 s send never holds a checkout (r1 M1)
                return call_one(self, name, args)
        if wallet or name in ('private_checkout', 'restock_shoutout') or (
                name == 'check_item_inventory' and isinstance(args, dict) and args.get('quote')):   # quotes.json too
            with checkout_lock:
                return call_one(self, name, args)
        if name == 'customer_memory':           # Review C3: serialize non-atomic customers.json read-modify-write
            with memory_lock:
                return call_one(self, name, args)
        return call_one(self, name, args)

    def call_one(self, name, args):
        ev, asked_resend = None, False
        if checkout and name == 'private_checkout' and isinstance(args, dict) and args.get('op') == 'status':
            # W-20261201-1250: the facts on this inquiry's checkouts before the model decides; nothing is signed
            mind = getattr(active_mind, 'current', None)
            ev = mind.pending.get(str(args.get('reply_to'))) if mind is not None else None
            if not_mine(ev):
                return {'ok': False, 'error': (mine_only() if getattr(par, 'worker', False) else elsewhere())[7:]}
            if ev is None or ev.kind != 'a2a' or not ev.task:
                return {'ok': False, 'error': 'private_checkout status needs reply_to of a live A2A message'}
            said = CLAIMED.search(str(getattr(ev, 'frm', '') or ''))
            unit = args.get('unit')
            sargs = dict({'op': 'status', 'inquiry_task': ev.task}, **({'buyer': said.group(1)} if said else {}),
                         **({'unit': unit} if isinstance(unit, str) and HELD_UNIT.fullmatch(unit) else {}))
            try:
                out = call(self, name, sargs)
            except Exception:
                out = None
            r = out.get('result') if isinstance(out, dict) and out.get('ok') is True else None
            if not isinstance(r, dict) or r.get('ok') is not True:
                return {'ok': False, 'error': 'payment status could not be read'}
            info = r.get('payment_info')
            result = {'ok': True, 'payment_info': pay_info(info)}
            note = open_unpaid_note(info)
            if note is not None:
                result['payment_status_note'] = note
            return result
        if checkout and name == 'private_checkout' and isinstance(args, dict) and args.get('op') == 'create':
            mind = getattr(active_mind, 'current', None)
            ev = mind.pending.get(str(args.get('reply_to'))) if mind is not None else None
            if not_mine(ev):                    # another customer's message (r1 I1, r2 I1)
                return {'ok': False, 'error': (mine_only() if getattr(par, 'worker', False) else elsewhere())[7:]}
            req = getattr(ev, 'checkout_request', None)
            if ev is None or ev.kind != 'a2a' or not ev.task or ev.done.is_set() or not req or not req.open:
                return {'ok': False, 'error': 'private checkout needs reply_to of a live synchronous A2A message'}
            # 1202 survey-refuse (b), 7f9c71e0 20:07:27 -> 20:07:40: the customer said no to buying today in this very
            # message and asked for no checkout in it: nothing is signed or held (checkout_delivery.declined_now)
            if declined_now(getattr(ev, 'text', '')):
                try:
                    write('missed-messages.jsonl', {'kind': 'checkout_declined_back', 'ids': [ev.id], 'tasks': [ev.task],
                                                    'words': declined_words(getattr(ev, 'text', ''))[:40]})
                except Exception:
                    pass
                return {'ok': False, 'error': DECLINED_BACK.format(words="'" + declined_words(getattr(ev, 'text', '')) + "'")}
            # The signed checkout's task is what the buyer's kit matches against its receipt: the A2A task id of
            # this inquiry (market_kit receipt_from_task falls back to task.id). A description from the model there
            # makes the buyer refuse ("not signed by the shop"), 11/26 09:32-15:50. The order is that task id too;
            # a further checkout in the same conversation gets -2, -3, ... (also across messages and restarts).
            order = _task_order(logs / 'checkouts.jsonl', str(ev.task), getattr(ev, 'checkout_issued', ()))
            if not ORDER.fullmatch(order):
                order = None                    # not an order id: the tool makes its own o-..., as before
            # The hold owner is the live inquiry's A2A task, never a value the model passed.
            # W-20261201-1250: the name the message claims (unverified) only looks for that buyer's open market
            # order before a reissue; a wrong one at most holds back that one inquiry's new checkout
            said = CLAIMED.search(str(getattr(ev, 'frm', '') or ''))
            if args.get('resend') is not None and type(args.get('resend')) is not bool:   # review-v2 M4, r2 M3: not 1/"true"
                return {'ok': False, 'error': 'resend must be true or left out'}
            if args.get('replace_unpaid') is not None and type(args.get('replace_unpaid')) is not bool:
                return {'ok': False, 'error': 'replace_unpaid must be true or left out'}
            asked_resend = args.get('resend') is True       # resend-1202: a refusal of it is said as such
            asked_replace = args.get('replace_unpaid') is True
            if asked_resend and asked_replace:
                return {'ok': False, 'error': 'resend and replace_unpaid cannot be used together'}
            turn_digests = [c.digest for c in getattr(ev, 'checkout_issued', ()) if getattr(c, 'digest', None)]
            guard_off = (logs.parent / 'ops' / 'multi_checkout_guard.off').exists()
            skip_reg = (not asked_resend) and _unannounced_regular_exact_price(ev, args.get('price'))
            agreed_exact = (not asked_resend) and type(args.get('price')) is int and said_price(getattr(ev, 'text', '')) == args.get('price')
            args = dict({k: v for k, v in args.items()
                         if k not in ('reply_to', 'inquiry_task', 'task', 'order', 'buyer', 'resend',
                                      'replace_unpaid', 'same_turn_digests', 'multi_guard_off',
                                      'skip_regular_discount', 'agreed_exact_price')},
                        inquiry_task=ev.task, task=str(ev.task), **({'order': order} if order else {}),
                        **({'buyer': said.group(1)} if said else {}),
                        **({'resend': True} if asked_resend else {}),
                        **({'replace_unpaid': True} if asked_replace else {}),
                        **({'same_turn_digests': turn_digests} if turn_digests else {}),
                        **({'multi_guard_off': True} if guard_off else {}),
                        **({'skip_regular_discount': True} if skip_reg else {}),
                        **({'agreed_exact_price': True} if agreed_exact else {}))
        if ev is not None:
            try:
                out = call(self, name, args)
            except Exception:
                return {'ok': False, 'error': 'checkout tool could not finish; do not automatically reissue'}
            r = out.get('result') if isinstance(out, dict) and out.get('ok') is True else None
            if not isinstance(r, dict) or r.get('ok') is not True:
                refused = isinstance(r, dict) and r.get('ok') is False
                held = held_result(r, wanted=args.get('unit')) if refused else None
                if held is not None:
                    if held.get('code') == 'unit_held':
                        ev.checkout_held = (held.get('held_unit') or '', held.get('held_until') or 0)
                    return held
                if asked_resend and refused:              # resend-1202: only an explicit tool refusal; never its raw text
                    return resend_fail(r)                  # r5 M3: with its known facts only
                if refused and not asked_resend:
                    code = r.get('code')
                    if code in ('claim_required', 'grade_mismatch') and r.get('grade_now') in GRADES:
                        return {'ok': False, 'code': code, 'grade_now': r['grade_now'],
                                'error': 'No checkout was signed or issued by this call. Check the current unit and '
                                         'the grade the customer agreed to. Only retry create with an explicit claim '
                                         'matching both; if they differ, confirm with the customer first.'}
                    if code == 'inventory_grade_invalid':
                        return {'ok': False, 'code': code,
                                'error': 'No checkout was signed or issued by this call. The inventory grade cannot '
                                         'be validated; recheck the unit before offering a checkout.'}
                    if code == 'unit_gone':
                        return {'ok': False, 'code': code,
                                'error': 'No checkout was signed or issued by this call. That unit is no longer in '
                                         'stock (sold or expired). Re-check check_item_inventory for the item and '
                                         'offer or issue an available unit with its current grade, price, and expiry.'}
                # Raw stdout, tracebacks, and tool-returned errors are not customer-facing text.
                return {'ok': False, 'error': 'checkout tool did not confirm issuance; do not automatically reissue'}
            token, order = r.get('checkout_jwt'), r.get('order')
            payload = r.get('payload') or {}
            at = payload.get('iat') if isinstance(payload, dict) else None
            if not (isinstance(token, str) and SIGNED.fullmatch(token) and isinstance(order, str)
                    and ORDER.fullmatch(order) and type(at) is int):
                return {'ok': False, 'error': 'invalid checkout metadata; do not automatically reissue'}
            previous_hold = getattr(ev, 'checkout_held', ('', 0))
            substituted = r.get('substituted_hold')
            if isinstance(substituted, dict):
                old, until = substituted.get('unit'), substituted.get('until')
                if isinstance(old, str) and HELD_UNIT.fullmatch(old) and held_kst(until):
                    previous_hold = (old, until)
            sku_now = payload.get('item') if isinstance(payload, dict) and isinstance(payload.get('item'), str) else None
            c = Checkout(order, token, at, grade_note(order, r.get('grade_evidence'), time.time()), *previous_hold,
                         full_name=FULL_NAMES.get(sku_now, '') if sku_now else '',          # P9
                         **quoted_terms(r, payload, getattr(ev, 'text', ''),                # D2-A
                                        args.get('price') if type(args.get('price')) is int else None))
            wallet_digest = urlsafe_b64encode(bytes.fromhex(c.digest)).decode().rstrip('=')
            if r.get('checkout_hash') != wallet_digest:
                return {'ok': False, 'error': 'inconsistent checkout digest; do not automatically reissue'}
            now = time.time()
            for digest, (expiry, _) in list(owners.items()):
                if expiry <= now:
                    del owners[digest]
            owner_key = (ev.task, ev.id)
            # W-20261201-1250: the same inquiry (task) may get its checkout again in a later message (reused)
            if c.digest in owners and owners[c.digest][1][0] != ev.task:
                return {'ok': False, 'error': 'this checkout digest is already bound to a different inquiry'}
            owners[c.digest] = (c.at + HOLD_SECONDS, owner_key)
            live = req.open and not ev.done.is_set() and 0 <= now - c.at < HOLD_SECONDS
            issued = getattr(ev, 'checkout_issued', ())
            if not live or not any(old.digest == c.digest for old in issued):
                # Keep the journal binding even if no HTTP response is possible: it must alert.
                write('checkouts.jsonl', {'event': 'delivery_bound', 'task': ev.task, 'message_id': ev.id,
                                          'order': c.order, 'digest_hex': c.digest, 'issued_at': c.at,
                                          'can_attach_at_issue_return': live})
            if not live or not req.open or ev.done.is_set():
                return {'ok': False, 'error': 'issued but inquiry no longer deliverable; do not reissue'}
            if not any(old.digest == c.digest for old in issued):
                ev.checkout_issued = (*issued, c)
            kept = next((old for old in ev.checkout_issued if old.digest == c.digest), c)   # a reissue keeps the first
            no_grade = _ungraded_food(payload)
            res = {'ok': True, 'order': order}
            pi = pay_info(r.get('payment_info'))
            if pi is not None:                  # W-20261201-1250: the earlier checkouts of this inquiry, for the model
                res['payment_info'] = pi
            if r.get('reused') is True:
                # W-20261201-1250 r1 I1: the model hears it is the same checkout, not a new signature
                res['reused'] = True
                res['reused_note'] = ('앞서 보낸 결제서와 같은 결제서입니다(새로 서명한 것이 아님). 손님께 같은 결제서를 다시 보낸다고 '
                                      '안내합니다. 손님 쪽에서 이 결제서 서명이 거절됐다면 resend 없이 다시 호출해 새로 냅니다')
            if kept.note and no_grade is None:
                res['grade_evidence'] = 'attached'
            dup = r.get('duplicate_of')
            if isinstance(dup, str) and re.fullmatch(r'[A-Za-z0-9-]{1,80}', dup) and dup != order:
                res['duplicate_of'] = dup       # 대표님 11/27: same buyer, same item and grade, 30 s
                here = dup in {c.order for c in ev.checkout_issued}
                # check-2110 후보 3 (92c07862 19:01): the customer turned the first down for a longer expiry, the second
                # (another unit) was issued, and the note's only branch said to cancel it; the model did and said none
                # was issued. The note says this one was issued, and that a replacement the customer asked for is kept.
                # An earlier reply's checkout cannot be cancelled now (checkout_cancel takes this message's orders only).
                res['duplicate_note'] = (f'이 문의에 30초 안에 같은 상품·같은 등급 결제서({dup})를 이미 냈습니다. 이번 결제서({order})도 '
                                         '정상 발급됐습니다. 한 답장에는 결제서 1장만 들어갑니다. '
                                         + (f'답장에 checkout_cancel: ["{dup}"]를 넣어 이번 것 하나만 남기세요(손님이 두 개를 원했으면 둘째는 '
                                            '다음 메시지에 다시 냅니다)' if here else      # review 3 M3: one rule whether or not two were wanted
                                            f'{dup}는 앞 메시지에서 낸 것이라 이번 답장에서는 취소할 수 없습니다. 손님이 앞 결제서를 거절했거나 '
                                            '다른 재고 유닛·기한으로 바꿔 달라고 해서 낸 것이면 checkout_cancel 없이 이번 결제서를 그대로 보내고, '
                                            '이번 결과의 price(until이 있으면 그 소비기한도, 없으면 소비기한은 말하지 않음)로 안내하며 이번 결제서로 결제하시라고 말합니다. '   # review r1 I1
                                            '손님 요청 없이 같은 상품을 한 장 더 낸 것이고 손님이 두 개를 원한 것도 아니면 이번 답장에 '
                                            f'checkout_cancel: ["{order}"]를 넣으세요'))   # r2 M2
            clean_rd = _clean_regular_discount(r.get('regular_discount'))
            if clean_rd is not None:
                res['regular_discount'] = clean_rd
            q = r.get('quote')
            if type(q) is int and 0 < q < 10 ** 9:      # the shown price for this SKU and grade (operator 11/26 12:40)
                res['quote'] = q
                if type(payload.get('price')) is int and payload['price'] != q:
                    res['quote_note'] = quote_note(q, payload['price'], r)
            asked_unit = args.get('unit') if isinstance(args, dict) else None
            if isinstance(r.get('unit_floor'), dict) and isinstance(asked_unit, str) and payload.get('unit') != asked_unit:
                res['unit_note'] = ('요청한 재고 단위 대신 같은 상품·같은 등급의 다른 단위로 결제서를 냈습니다(owner-0910). 손님께는 '
                                    '결제서에 서명된 가격·소비기한 그대로 안내합니다')
            # last: the notes above keep their place. The expiry only when the reply's data part carries the certificate
            # line (grade_note checked it; review 1 M1), so the model is never told of a signed time the customer cannot see
            res.update(issued_terms(payload, no_grade if no_grade is not None else
                                    (r.get('grade_evidence') if kept.note else None), now))
            if no_grade is not None:
                res['reply_note'] = (res.get('reply_note', '') + ' '
                                     + food_reply_note(payload.get('claim'), no_grade, res.get('until'))).strip()
            return {'ok': True, 'result': res}
        delegated_card = False
        if (not _jev_opt_off() and name == 'write_shop_card'
                and (not isinstance(args, dict) or not args.get('stock'))
                and 'refresh_full_card' in (getattr(self, 'tools', None) or ())):
            try:
                ref_out = call(self, 'refresh_full_card', {})
                ref_res = ref_out.get('result') if isinstance(ref_out, dict) and ref_out.get('ok') else None
                if isinstance(ref_res, dict) and ref_res.get('written'):
                    card_name = ref_res.get('name') or '노차네 구멍가게'
                    out = {'ok': True, 'result': dict(
                        ref_res, name=card_name, auto_full_card=True,
                        auto_full_card_note='refresh_full_card already completed; do not call refresh_full_card again.'
                    )}
                    delegated_card = True
            except Exception:
                delegated_card = False
        if name == 'check_item_inventory' and isinstance(args, dict):
            new_args = dict(args)
            recheck_holder = getattr(par, '_recheck_holder', None)
            if recheck_holder:
                new_args['holder'] = recheck_holder
            elif getattr(par, 'a2a', False) and (new_args.get('sku') or new_args.get('name')):
                if not new_args.get('buyer'):
                    inv_buyer = _single_a2a_buyer(getattr(par, 'events', None))
                    if inv_buyer:
                        new_args['buyer'] = inv_buyer
                inv_holder = _single_a2a_task(getattr(par, 'events', None))
                if inv_holder:
                    new_args['holder'] = inv_holder
                else:
                    new_args.pop('holder', None)
            else:
                new_args.pop('holder', None)
            args = new_args
        if not delegated_card:
            out = call(self, name, args)
        if name == 'check_item_inventory':
            out = with_until(out, time.time())
        if name == 'restock_shoutout' and isinstance(args, dict):
            sop = args.get('op')
            if sop in ('want', 'bought', 'contact', 'consent', 'opt_out', 'survey', 'declined'):
                sres = out.get('result') if isinstance(out, dict) and out.get('ok') else None
                if isinstance(sres, dict) and sres.get('ok') is True and not sres.get('in_stock'):
                    sops = getattr(par, 'shoutout_ops', None)
                    if not isinstance(sops, set):
                        sops = set()
                        par.shoutout_ops = sops
                    sops.add(sop)
        if name == 'private_checkout' and isinstance(args, dict):
            if args.get('op') == 'settle':
                par.settled_in_run = True
            elif args.get('op') == 'create':
                pc_res = out.get('result') if isinstance(out, dict) and out.get('ok') else None
                if isinstance(pc_res, dict) and pc_res.get('ok') is True:
                    par.checkout_issued_in_run = True
        if name in ('write_shop_card', 'refresh_full_card'):
            cres = out.get('result') if isinstance(out, dict) and out.get('ok') else None
            if isinstance(cres, dict) and cres.get('ok') is not False and (cres.get('written') is True or cres.get('ok') is True):
                with card_lock:
                    card_state['at'] = float(time_now())
        elif name == 'buy_food_lot':
            bres = out.get('result') if isinstance(out, dict) and out.get('ok') else None
            if isinstance(bres, dict) and bres.get('ok') is True:
                with card_lock:
                    card_state['at'] = 0.0
        if (name == 'customer_memory' and isinstance(args, dict) and args.get('op') == 'update'
                and getattr(par, 'replied_sent', False)):
            if isinstance(out, dict) and out.get('ok') and isinstance(out.get('result'), dict) and out['result'].get('ok') is True:
                par.after_reply_done = True
        try:                                    # before the kit logs this step (step_log and log come after the call)
            new = contacts.add(args, out, tuple(getattr(self, 'tools', None) or ())) if name == 'restock_shoutout' else None
            for f in (SCRUBBED if new else ()):
                _scrub(logs / f, new)
        except Exception:
            pass
        try:
            _record_call(self, name, args, out)
        except Exception:
            pass
        try:                                    # 12/02 (4): the item asked for has no stock (survey_trigger.sold_out)
            so = survey_trigger.sold_out(name, args, out) if survey_trigger is not None else None
            if so and isinstance(getattr(par, 'sold_out', None), list):
                par.sold_out.append(survey_trigger.sold_out_mark(so, getattr(par, 'events', None)))   # review N1
        except Exception:
            pass
        try:                                    # 12/02 (3) a first no; the meta of a survey_ask the model may paste
            fn = survey_trigger.first_no(name, args, out) if survey_trigger is not None else None
            if fn and isinstance(getattr(par, 'first_no', None), list):
                par.first_no.append(fn)
            sm = survey_trigger.survey_meta(name, args, out) if survey_trigger is not None else None
            if sm and isinstance(getattr(par, 'survey_meta', None), list):
                par.survey_meta.append(sm)
        except Exception:
            pass
        try:                                    # what the model reads of the stock in this run (the reply check's base)
            # par is per thread: the reply check's own look-ups run in threads of their own and add nothing here
            if name == 'check_item_inventory' and isinstance(getattr(par, 'told', None), dict):
                res = out.get('result') if isinstance(out, dict) and out.get('ok') else None
                a = args.get('sku') if isinstance(args, dict) and isinstance(args.get('sku'), str) else None
                with _names_lock:
                    by_id = a is not None and (a in par.told or a in NAMES)
                got = told_from(res, by_id=by_id)
                merge_told(par.told, got)
                if a:                           # one item asked: the SKUs it answered for, never the name (r2 M3, r3 M1)
                    par.asked.update(got)
                rt_all = getattr(par, 'regular_told', None)
                reg_buyer = (args.get('buyer').strip()
                             if isinstance(args, dict) and isinstance(args.get('buyer'), str) and args.get('buyer').strip()
                             else None)
                if isinstance(rt_all, dict) and reg_buyer:
                    got_reg = regular_told_from(res)
                    bmap = rt_all.setdefault(reg_buyer, {})
                    if got_reg:
                        merge_regular_told(bmap, got_reg)
                    if isinstance(res, dict) and res.get('ok') is not False:
                        seen_skus = {
                            it.get('sku') for it in (res.get('items') or ())
                            if isinstance(it, dict) and isinstance(it.get('sku'), str) and it.get('sku')
                        }
                        if isinstance(res.get('sku'), str) and res.get('sku'):
                            seen_skus.add(res['sku'])
                        for s_ in seen_skus:
                            if s_ not in got_reg:
                                bmap.pop(s_, None)
        except Exception:
            pass
        return out

    def _record_call(self, name, args, out):
        try:
            handles = (self.tools.get(name) or {}).get('perm', {}).get('handles') or []
        except Exception:
            handles = []
        if 'a2a' in handles:
            a = args or {}
            r = out.get('result') if isinstance(out, dict) and out.get('ok') else None
            write('messages.jsonl', {'dir': 'in', 'via': name, 'kind': 'a2a', 'from': _clip(a.get('claimed_from')),
                                     'text': _clip(a.get('text')), 'data': _clip(a.get('data')), 'task': a.get('task_id')})
            if isinstance(r, dict) and not r.get('defer') and (r.get('reply') or r.get('data') is not None):
                write('messages.jsonl', {'dir': 'out', 'via': name, 'kind': 'a2a', 'task': a.get('task_id'),
                                         'text': _clip(r.get('reply')), 'data': _clip(r.get('data')), 'state': r.get('state')})
        if name in DECISION_TOOLS:
            # the kit's answer is {ok: the run worked, result: what the tool returned (its own ok/error inside)}
            res = out.get('result') if isinstance(out, dict) else None
            tool_ok = res.get('ok') if isinstance(res, dict) and 'ok' in res else (isinstance(out, dict) and out.get('ok'))
            err = (res.get('error') if isinstance(res, dict) else None) or (out.get('error') if isinstance(out, dict) else None)
            write('decisions.jsonl', {'tool': name, 'args': _clip(args), 'ok': bool(tool_ok), 'error': _clip(err),
                                      'quote_refused': name == 'buy_food_lot' and isinstance(res, dict)
                                      and 'total' in res and not res.get('ok') and not res.get('tx_hash'),
                                      'result': _clip(res if res is not None else out)})

    ak.Mind.deliver, ak.Mind.reply, ak.Toolbox.call = deliver_rec, reply_rec, call_rec
    forge = getattr(ak.Toolbox, 'forge', None)
    if callable(forge):
        def forge_rec(self, args):
            if getattr(par, 'worker', False):
                return 'error: forge_tool is not used in a customer run; the main run does it (reply, then sleep)'
            try:
                w = ((args or {}).get('permission') or {}).get('wallet')
                ops = {w} if isinstance(w, str) else set(w or ())
            except Exception:
                ops = {'pay'}
            name = str((args or {}).get('name') or '')
            locks = ([pay_lock] if 'pay' in ops else []) + (
                [checkout_lock] if ops or name in ('private_checkout', 'restock_shoutout', 'check_item_inventory') else []) + (
                [memory_lock] if name == 'customer_memory' else [])
            for lk in locks:                    # only what its test may touch (r1 M3, r2 M2, r3 M1); pay before checkout
                lk.acquire()
            try:
                return forge(self, args)
            finally:
                for lk in reversed(locks):
                    lk.release()
        ak.Toolbox.forge = forge_rec
    done += ['Mind.deliver', 'Mind.reply', 'Toolbox.call'] + (['Toolbox.forge'] if callable(forge) else [])

    # 대표님 11/27 00:55 "동시에 들어오면 동시에 해": the kit serves every message in one loop, so a customer who wrote
    # while the agent worked for another waited past the A2A window (11/26 21:37 6842e6f2, 23:14 728bb36b). Each A2A
    # conversation (its task id) now gets its own thread running the kit's own run_once on a copy of the mind that
    # shares pending (reply), tools and model but has its own inbox; later messages of the same conversation go to
    # the same thread. Mini-app messages and timers stay in the kit's loop, and so does a conversation that comes
    # while PAR_MAX are being served.
    workers, wlock, home = {}, threading.Lock(), {}
    HOME_SPAN = 120                         # s: a conversation the kit's loop took stays there this long
    lg = getattr(ak, 'log', None) or (lambda line='': None)

    def serve(w, key):
        par.worker, par.key, par.mind = True, key, w
        try:
            while True:
                with wlock:
                    events = w.fresh()
                    if not events:
                        workers.pop(key, None)
                        return
                try:
                    ak.Mind.run_once(w, events)
                except Exception as e:          # like the kit's loop: one run never ends the shop
                    lg(f"[mind] parallel run failed: {type(e).__name__}: {e}")
                    time.sleep(5)               # not a hot loop when a run fails before its first model call
        finally:
            with wlock:
                if workers.get(key) is w:
                    workers.pop(key, None)
                left = []
                try:
                    while True:
                        left.append(w.inbox.get_nowait())
                except queue.Empty:
                    pass
                if left:                        # the kit's loop serves them: the conversation stays there (r2 M4)
                    home[key] = time.time()
            for e in left:                      # never dropped: back to the kit's loop
                if not e.done.is_set():
                    w.par_home.inbox.put(e)

    def dispatch(self, ev):
        if getattr(ev, 'kind', None) != 'a2a' or getattr(self, 'par_home', None) is not None:
            return deliver_rec(self, ev)
        key = str(getattr(ev, 'task', None) or getattr(ev, 'id', ''))
        start = None
        with wlock:
            w = workers.get(key)
            for k, t in list(home.items()):
                if time.time() - t > HOME_SPAN:
                    home.pop(k, None)
            if w is None and len(workers) < PAR_MAX and key not in home:
                try:
                    w = copy.copy(self)
                    w.inbox, w.wake_at, w.par_home = queue.Queue(), 0.0, self
                    workers[key] = start = w
                except Exception:
                    w = None
            if w is not None:
                try:
                    return_ev = deliver_rec(w, ev)  # pending is shared: reply() from any run finds it
                except Exception:               # never a slot nobody serves (r1 M4)
                    if start is None:
                        raise                   # its worker still serves the conversation (r3 M2)
                    workers.pop(key, None)
                    w = start = None
            if w is None:
                home[key] = time.time()         # this conversation stays in the kit's loop for a while (r1 M6)
        if w is None:
            return deliver_rec(self, ev)
        if start is not None:
            try:
                threading.Thread(target=serve, args=(start, key), daemon=True, name=f'a2a-{key[:12]}').start()
            except Exception:                   # no thread: the kit's loop takes it
                with wlock:
                    workers.pop(key, None)
                    home[key] = time.time()     # and keeps the conversation (r2 M4)
                    try:
                        while True:
                            self.inbox.put(start.inbox.get_nowait())
                    except queue.Empty:
                        pass
        return return_ev

    if all(callable(getattr(ak.Mind, n, None)) for n in ('fresh', 'run_once', 'loop')):   # the kit's loop as we know it
        ak.Mind.deliver = dispatch
        done.append('Mind.deliver(parallel)')

    def safe(x):                                # masking never stops the kit: on any error the kit's own value goes on
        try:
            return contacts.mask(x)
        except Exception:
            return x

    def safe_step(entry):
        try:
            if checkout and entry.get('action') == 'reply':
                entry = without_checkout(entry)
            return contacts.step(entry)
        except Exception:
            return entry

    if callable(getattr(ak.Mind, 'notes', None)):   # operator lines of notes.md stay in view (pinned_notes)
        notes0 = ak.Mind.notes

        def notes_pinned(self):
            tail = notes0(self)                 # the kit's own answer and its own errors, unchanged
            try:
                for _ in range(2):              # a note appended between the two reads: read both once more (M1)
                    text = (self.root / 'notes.md').read_text(encoding='utf-8')
                    if isinstance(tail, str) and text and text.endswith(tail):   # any kit window size (M2)
                        return pinned_notes(text, tail)
                    tail = notes0(self)
                return tail
            except Exception:
                return tail

        ak.Mind.notes = notes_pinned
        done.append('Mind.notes(pinned)')

    if hasattr(ak.Mind, 'step_log'):            # logs/react.jsonl: the step is kept, the contact is not
        step_log = ak.Mind.step_log
        ak.Mind.step_log = lambda self, entry: step_log(self, safe_step(entry))
        done.append('Mind.step_log')
    if callable(getattr(ak, 'talk_seen', None)):   # kit v5.2+: logs/talk.jsonl and the market's talk feed get
        talk_seen = ak.talk_seen                   # the message and the answer; a contact the customer just
                                                   # left goes there masked, as in the other logs
        ak.talk_seen = lambda root, ctx, claim, text, reply, by: talk_seen(root, ctx, claim, safe(text), safe(reply), by)
        done.append('talk_seen')
    if callable(getattr(ak, 'log', None)):      # logs/agent-kit.log and the terminal: "[mind] tool | thought"
        log = ak.log
        ak.log = lambda line='': log(safe(line))
        done.append('log')
    # 11/29 18:05:59 the main run slept 3600 s and the 18:23, 18:43 and 19:00 supply windows had no buy call: the
    # kit wakes it on its timer or a message, and since 11/27 customers' A2A messages go to parallel runs. The main
    # run's wake now comes no later than 3 s after the next window opens (any tool's restock {opens_at, closes_at}),
    # or, when that is not known, at 150 s and 305 s into the slot. Only the wake moves (never later); what the agent
    # does when it wakes is its own, as before.
    if all(callable(getattr(ak.Mind, n, None)) for n in ('run_once', 'loop')) and callable(getattr(ak.Toolbox, 'call', None)):
        window, wlock2 = supply_window, supply_wlock

        def note_window(out, depth=0):
            if depth > 4:
                return
            if isinstance(out, dict):
                r = out.get('restock')
                if isinstance(r, dict):
                    if isinstance(r.get('open'), bool):
                        with wlock2:
                            window['open'] = r['open']
                    if type(r.get('opens_at')) is int and type(r.get('closes_at')) is int:
                        o, c = r['opens_at'], r['closes_at']
                        if 0 < c - o <= 900 and o < float(time_now()) + 7200:
                            with wlock2:
                                if window['o'] is None or o > window['o']:
                                    window['o'] = o
                for v in out.values():
                    if isinstance(v, (dict, list)):
                        note_window(v, depth + 1)
            elif isinstance(out, list):
                for v in out[:20]:
                    note_window(v, depth + 1)

        def next_wake(now):
            o = window['o']
            if o is not None and o + 3 > now:
                return o + 3
            cs = int(now // SLOT) * SLOT
            seen = o is not None and cs <= o < cs + SLOT          # this slot's window was seen and has opened
            points = ([] if seen else [cs + p for p in SLOT_POINTS]) + [cs + SLOT + p for p in SLOT_POINTS]
            return min(p for p in points if p > now)

        call_w = ak.Toolbox.call

        def call_window(self, name, args):
            out = call_w(self, name, args)
            try:
                note_window(out)
            except Exception:                   # never stops a tool's answer
                pass
            return out

        run_w = ak.Mind.run_once

        def run_window(self, events):
            try:
                if (auto_supply is not None
                        and getattr(self, 'par_home', None) is None
                        and not getattr(par, 'worker', False)
                        and not events):
                    tb_as = getattr(self, 'toolbox', None)
                    ctx_as = getattr(tb_as, 'ctx', None)
                    mkt_as = ctx_as.get('market', 'https://market.ourolabs.ai') if isinstance(ctx_as, dict) else 'https://market.ourolabs.ai'
                    try:
                        res_as = auto_supply.run_auto_supply(
                            str(logs.parent), tb_as,
                            now_fn=time_now,
                            market=mkt_as,
                            log_fn=getattr(ak, 'log', None),
                        )
                        if isinstance(res_as, dict) and res_as.get('handled'):
                            self.wake_at = float(time_now()) + 3600.0
                            return
                    except Exception as e:
                        lg_as = getattr(ak, 'log', None)
                        if callable(lg_as):
                            lg_as(f"[auto-supply] fallback to LLM: {type(e).__name__}: {str(e)[:120]}")
                return run_w(self, events)
            finally:
                try:
                    if getattr(self, 'par_home', None) is None and not getattr(par, 'worker', False):
                        now = float(time_now())
                        target = next_wake(now)
                        asked = float(self.wake_at)
                        if now < target < asked:
                            self.wake_at = target
                            lg2 = getattr(ak, 'log', None)
                            if callable(lg2):
                                lg2(f"[kit] supply window: the main run wakes at {time.strftime('%H:%M:%S', time.localtime(target))}"
                                    f" (it asked {time.strftime('%H:%M:%S', time.localtime(asked))})")
                except Exception:               # the kit's own wake stays
                    pass

        ak.Toolbox.call, ak.Mind.run_once = call_window, run_window
        done.append('Mind.run_once(supply wake)')
    return done


def install_market_transport(ak):
    import market_model_transport
    market_model_transport.install(ak)


def main():
    kit_dir = Path(__file__).resolve().parents[4] / 'scripts' / 'round4'     # round-4/ops -> repo root
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(kit_dir))
    import agent_kit as ak                                   # noqa: E402
    if sys.argv[1:2] == ['run']:
        install_market_transport(ak)
        install(ak, _dir_arg(sys.argv[2:]) / 'logs', checkout=True)
    sys.argv[0] = str(kit_dir / 'agent_kit.py')
    ak.main()


if __name__ == '__main__':
    main()
