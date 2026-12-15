"""contact_book: who bought what from us and when, and the one-to-one first contact over A2A (대표님 12/1 18:24 "먼저 연락할
방법을 수집", 18:31 "포럼에서만 그치지 말고 실제 1대1 연락까지", 18:34 "슬슬 떨어졌을 때쯤 사서 먼저 연락해서 팔자, 이 연락처를
모아 놔야 해").

Two jobs on one daemon thread of the kit process (started next to forum_menu; it has the shop token):

1. The book (logs/contact-book.json, every BOOK_EVERY s): our own settled sales (logs/sales.jsonl) joined to the
   customer who wrote in that conversation (logs/messages.jsonl, the sale's checkout_order is the task or task-N),
   so restock_shoutout op due knows each customer's purchase times per SKU. Only our own records: other shops' sales
   on the public ledger are never put here (and never said to a customer).
2. Cards (every CARD_EVERY s): GET /api/agents. A buyer with an A2A card can be written to first.
   - no consent or contact question goes to anyone (대표님 12/01 #14815; the one consent message to '아이패드 손님'
     went out once on 12/1 and was answered no).
   - the survey (one sentence, SURVEY_Q) to a buyer with a card who has not opted out: '지난' when they bought from us
     before (at most once per SURVEY_PAST_GAP), '안 산' when a checkout we gave them expired unpaid in the last
     SURVEY_LOST_WINDOW (logs/lost_deals.jsonl, lost_deal_auto). One ask a customer a day across every path
     (restock_shoutout's asks after a sale or a last no are in the same logs/survey.jsonl); the ask row is written
     before the send, the A2A answer is logged as an answer with contacts masked.
   - any other buyer with a card: only if they agreed (shoutout.json customers[name].consent), did not opt out, and
     restock_shoutout left them a repurchase notice with an offer (a unit kept for them, at the regular price, never
     under the floor): one message a customer per PUSH_DAY_CAP (24 h).
   Every send writes its key (customer|day|kind) to logs/contact-push.json BEFORE the POST: a crash or a lost answer
   never sends twice. A customer without a card gets nothing pushed (their notice waits for their next message).

Turn it off without a restart: create ops/contact_push.off (the book is still written). Logged to
logs/contact-push.jsonl. No wallet, no payment, never another shop's name, price or sale in a message."""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = 'https://market.ourolabs.ai'
BOOK_EVERY = 600
CARD_EVERY = 600
TICK = 60
MSGS_TAIL = 32 << 20             # bytes of messages.jsonl read (5.4 MB on 12/1)
SALES_TAIL = 20000               # sales.jsonl lines read
CHECKOUTS_TAIL = 16 << 20        # bytes of checkouts.jsonl read (issued rows carry the buyer's name)
NAME = re.compile(r'[가-힣]{2,6}-[0-9a-f]{4}')   # a village customer's name (the ledger and the forum use the same)
BOOK_TS_KEEP = 20                # purchase times kept per customer and SKU
PUSH_DAY_CAP = 86400             # one pushed message per customer per this long
IPAD = '아이패드 손님'
SHOP_NAME = '노차네 구멍가게(nocha12)'
SURVEY_Q = '솔직하게, 우리 가게 좋은 점 하나랑 아쉬운 점 하나만 알려 주실래요?'   # same words as restock_shoutout
SURVEY_GAP = 86400               # one survey ask a customer a day, all paths together
SURVEY_PAST_GAP = 7 * 86400      # a past customer ('지난') at most once a week
SURVEY_LOST_WINDOW = 6 * 3600    # an unpaid checkout ('안 산') is asked about within this long of its lost-deal row
SURVEY_PENDING_TTL = 24 * 3600   # a survey owed (logs/survey-pending.json) is sent within this long of its event
PHONE = re.compile(r'(?<!\d)(?:0\d{1,2}[- .]?\d{3,4}[- .]?\d{4})(?!\d)')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
try:                                                    # 12/02 G: the memory graph (ops/ax_memory.py), read on this thread
    import ax_memory as _axm
except Exception:                                       # missing or broken: the book and the pushes go on without it
    _axm = None
try:                                                    # 12/01 survey trigger: pending surveys, the narrow stop (review N1)
    import survey_trigger as _st
except Exception:                                       # missing or broken: no pending surveys, the old stop words
    _st = None
STOP = _st.STOP if _st else re.compile(r'그만\s*(?:보내|하세요|해\s*주|받)|보내지\s*(?:마|말)|원치\s*않|수신\s*거부|unsubscribe', re.I)
_SAYS = re.compile(r'"from": "an agent that says it is \'([^\'"]{1,60})\'')
_TASK = re.compile(r'"task": "([0-9A-Za-z][0-9A-Za-z_.:-]{0,79})"')


def _tail_text(path, limit):
    with open(path, 'rb') as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - limit))
        return f.read().decode('utf-8', 'replace')


def build_book(root, now=None):
    """{'ts', 'buys': {customer: {sku: [[ts, order], ...]}}, 'names': {sku: name}} from our sales and messages."""
    now = time.time() if now is None else now
    root = Path(root)
    who = {}
    try:
        data = _tail_text(root / 'logs' / 'messages.jsonl', MSGS_TAIL)
    except OSError:
        data = ''
    for line in data.splitlines():
        if '"dir": "in"' not in line:
            continue
        m, t = _SAYS.search(line), _TASK.search(line)
        if m and t and NAME.fullmatch(m.group(1)):
            who.setdefault(t.group(1), m.group(1))
    try:                                                # issued checkouts name their buyer (private_checkout v21)
        data = _tail_text(root / 'logs' / 'checkouts.jsonl', CHECKOUTS_TAIL)
    except OSError:
        data = ''
    for line in data.splitlines():
        if '"issued"' not in line or '"buyer"' not in line:
            continue
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict) and r.get('event') == 'issued' and isinstance(r.get('order'), str) \
                and isinstance(r.get('buyer'), str) and NAME.fullmatch(r['buyer']):
            who[r['order']] = r['buyer']
    buys, names, seen = {}, {}, set()
    try:
        lines = (root / 'logs' / 'sales.jsonl').read_text(encoding='utf-8', errors='replace').splitlines()[-SALES_TAIL:]
    except OSError:
        lines = []
    for line in lines:
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(r, dict):
            continue
        ts, sku, co, order = r.get('ts'), r.get('sku'), r.get('checkout_order'), r.get('order')
        if type(ts) not in (int, float) or not isinstance(sku, str) or not sku or not isinstance(co, str):
            continue
        key = order or r.get('unit') or r.get('tx_hash')
        if key in seen:
            continue
        seen.add(key)
        c = who.get(co)
        if c is None:
            base = re.sub(r'-\d{1,3}$', '', co)
            c = who.get(base) if base != co else None
        if not c:
            continue
        rows = buys.setdefault(c, {}).setdefault(sku, [])
        rows.append([float(ts), str(order or '')])
        if r.get('name'):
            names[sku] = str(r['name'])[:60]
    for c in buys.values():
        for sku in c:
            c[sku] = sorted(c[sku])[-BOOK_TS_KEEP:]
    return {'ts': now, 'buys': buys, 'names': names}


def write_json(path, obj):
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


def card_buyers(agents):
    """[(name, card url)] for buyers (not shops) that have an A2A card."""
    rows = agents.get('agents') if isinstance(agents, dict) else agents
    out = []
    for a in rows or []:
        if not isinstance(a, dict) or not a.get('card') or not isinstance(a.get('name'), str):
            continue
        roles = a.get('roles') or []
        if 'buyer' in roles and 'shop' not in roles:
            out.append((a['name'], str(a['card'])))
    return out


def day(now):
    return time.strftime('%Y-%m-%d', time.localtime(now))


def on_sale(inv, now):
    """{unit id} on sale now (not past its date), or None when the inventory could not be read (then no offer goes out)."""
    if not isinstance(inv, dict) or not isinstance(inv.get('units'), list):
        return None
    return {str(u['unit']) for u in inv['units'] if isinstance(u, dict) and u.get('unit')
            and (not _num(u.get('expires_at')) or _num(u.get('expires_at')) > now + 3600)}


def _said_stop(name, survey):
    return any(isinstance(r, dict) and r.get('status') == 'opt_out' and r.get('customer') == name for r in survey or [])


def survey_plan(name, c, survey, lost, past, now, pending=None):
    """('산'|'안 산'|'지난', lost order or None, ref or None) when this card holder may get the survey question now,
    else None. survey: rows of logs/survey.jsonl, lost: rows of logs/lost_deals.jsonl, past: names that bought from us,
    pending: logs/survey-pending.json rows (ops/survey_trigger.py: a sale of ours, an expired checkout, a first no
    and gone), the owed ones first."""
    if c.get('opt_out'):
        return None
    if _said_stop(name, survey):
        return None                                     # said stop to an A2A survey: never again
    if _st is not None and hasattr(_st, 'live_asks'):   # 12/02: an ask a withdrawn not_sent row corrects never went
        survey = _st.live_asks([r for r in survey or [] if isinstance(r, dict)])
    asks = [r for r in survey or [] if isinstance(r, dict) and r.get('status') == 'asked' and r.get('customer') == name]
    if any(now - _num(r.get('ts')) < SURVEY_GAP for r in asks):
        return None                                     # asked today, by any path
    owed = [p for p in pending or [] if isinstance(p, dict) and p.get('customer') == name and p.get('ref')
            and now - _num(p.get('ts')) < SURVEY_PENDING_TTL
            and not any(a.get('ref') == p['ref'] or _num(a.get('ts')) >= _num(p.get('ts')) - 600 for a in asks)]
    if owed:
        p = sorted(owed, key=lambda p: (p.get('kind') != '산', -_num(p.get('ts'))))[0]
        return p.get('kind') or '산', p.get('lost_order'), p['ref']
    for r in reversed(lost or []):
        if (isinstance(r, dict) and r.get('by') == 'lost_deal_auto' and r.get('customer') == name
                and now - _num(r.get('ts')) < SURVEY_LOST_WINDOW
                and not any(a.get('lost_order') == r.get('order') for a in asks)):
            return '안 산', r.get('order'), None
    if (name in (past or ()) or (c.get('buys') or {})) and not any(
            a.get('kind') == '지난' and now - _num(a.get('ts')) < SURVEY_PAST_GAP for a in asks):
        return '지난', None, None
    return None


def push_plan(cards, shout, state, now, units=None, survey=None, lost=None, past=None, pending=None, disputing=None):
    """[(name, card, kind, text, key)]: what may be sent now. Pure: the caller records each key before it sends.
    A repurchase offer goes once per notice event (review r1 I2), only while its unit is still on sale (units: on_sale()).
    The survey question is planned before the repurchase offer and takes the customer's one message of the day."""
    sent = state.get('sent') if isinstance(state.get('sent'), dict) else {}
    custs = (shout or {}).get('customers') if isinstance(shout, dict) else None
    custs = custs if isinstance(custs, dict) else {}
    out = []
    for name, card in cards:
        c = custs.get(name) if isinstance(custs.get(name), dict) else {}
        if c.get('opt_out') or _said_stop(name, survey):   # review N3: a stop to the survey stops the offers too
            continue
        if any(k.startswith(f'{name}|') and now - _num((v or {}).get('ts')) < PUSH_DAY_CAP for k, v in sent.items()):
            continue                                    # one message a customer per day
        # 12/05: no survey to a customer in a refund / payment-error / hash dispute (disputing: names, or '*' = unknown)
        sv = None if disputing == '*' or name in (disputing or ()) else survey_plan(name, c, survey, lost, past, now, pending)
        if sv:
            kind = 'survey:' + sv[0] + (':' + str(sv[1] or '') if sv[1] or sv[2] else '') + (':' + sv[2] if sv[2] else '')
            out.append((name, card, kind, SURVEY_Q, f'{name}|{day(now)}|survey'))
            continue
        if not c.get('consent'):                        # no consent: no offer
            continue
        if units is None:                               # stock unknown: say nothing about it being in stock
            continue
        offer = next((n for n in c.get('notices') or [] if isinstance(n, dict) and n.get('why') == 'repurchase'
                      and isinstance(n.get('offer'), dict) and n['offer'].get('price')
                      and str(n['offer'].get('unit') or '') in units
                      and f"{name}|{n.get('event') or n.get('sku')}|repurchase" not in sent), None)
        if not offer:
            continue
        o = offer['offer']
        item = str(offer.get('shown') or offer.get('name') or offer.get('sku'))[:40]
        text = (f"{name}님, 노차네 구멍가게(nocha12)예요. 지난번에 사 가신 {item} 지금 있어요. "   # facts only (review-merge-1202 I1)
                f"단골가 {o.get('grade', '')}등급 {int(o['price']):,}크레딧이에요(재고가 있는 동안). 필요하시면 저희 가게로 말씀만 주세요, 바로 결제서 드릴게요. "
                "이런 안내를 그만 받으시려면 '그만'이라고 해 주세요.")
        out.append((name, card, 'repurchase', text, f"{name}|{offer.get('event') or offer.get('sku')}|repurchase"))
    return out


def _num(v, default=0.0):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


class Book:
    def __init__(self, shop_dir, market, clock=time.time):
        self.dir, self.market, self.clock = Path(shop_dir), market, clock
        self.book_at = self.card_at = 0.0
        self.log = self.dir / 'logs' / 'contact-push.jsonl'
        self.state_path = self.dir / 'logs' / 'contact-push.json'
        self.mem = None

    def base(self):
        b = getattr(self.market, 'base', None)
        return b.rstrip('/') if isinstance(b, str) and b.startswith('http') else BASE

    def get_json(self, url, auth=False, timeout=10):
        headers = {}
        tok = (getattr(self.market, 'token', None) or {}).get('shop') if auth else None
        if tok:
            headers['authorization'] = 'Bearer ' + tok
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read().decode() or 'null')
        except urllib.error.HTTPError as e:
            return e.code, None
        except (urllib.error.URLError, OSError, ValueError):
            return 0, None

    def send(self, card_url, text):
        """A2A SendMessage to the card's interface (no shop token: it goes to another agent). (status, said)."""
        st, card = self.get_json(card_url, timeout=15)
        if st != 200 or not isinstance(card, dict):
            return st or 0, None
        url = ((card.get('supportedInterfaces') or [{}])[0] or {}).get('url') or card.get('url')
        if not isinstance(url, str) or not url.startswith('https://'):
            return 0, None
        msg = {'messageId': uuid.uuid4().hex, 'role': 'ROLE_USER', 'parts': [{'text': text}],
               'metadata': {'from': SHOP_NAME}}
        body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'SendMessage', 'params': {'message': msg}}).encode()
        req = urllib.request.Request(url, data=body, method='POST',
                                     headers={'content-type': 'application/json', 'A2A-Version': '1.0'})
        try:
            with urllib.request.urlopen(req, timeout=150) as r:
                res = json.loads(r.read().decode() or 'null')
                status = r.status
        except urllib.error.HTTPError as e:
            return e.code, None
        except (urllib.error.URLError, OSError, ValueError):
            return 0, None
        task = ((res or {}).get('result') or {}) if isinstance(res, dict) else {}
        task = task.get('task') or task
        said = ' '.join(str(p.get('text', '')) for p in (((task.get('status') or {}).get('message') or {}).get('parts') or [])
                        if isinstance(p, dict)) if isinstance(task, dict) else ''
        if isinstance(res, dict) and res.get('error'):
            return status, None
        return status, said[:500]

    def _write(self, row):
        with open(self.log, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')

    def state(self):
        """The push record, {} when there is none yet; None when it exists but cannot be read (review r1 M1: then
        nothing is sent and nothing overwrites it, so 'once, ever' stays once)."""
        try:
            with open(self.state_path, encoding='utf-8') as f:
                s = json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            return None
        return s if isinstance(s, dict) and isinstance(s.get('sent', {}), dict) else None

    def _rows(self, rel, limit=4 << 20):
        try:
            text = _tail_text(self.dir / rel, limit)
        except OSError:
            return []
        out = []
        for line in text.splitlines():
            if line.startswith('{'):
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
        return out

    def _survey_write(self, row):
        with open(self.dir / 'logs' / 'survey.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')

    def shoutout(self):
        try:
            with open(self.dir / 'shoutout.json', encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def once(self):
        now = self.clock()
        if now - self.book_at >= BOOK_EVERY:
            self.book_at = now
            b = build_book(self.dir, now)
            write_json(str(self.dir / 'logs' / 'contact-book.json'), b)
            self._write({'ts': now, 'book': len(b['buys']), 'skus': sum(len(v) for v in b['buys'].values())})
        if _axm is not None:                            # G: new ledger/talk/log rows every 10 min, consolidation every 30
            try:
                if self.mem is None:
                    self.mem = _axm.Memory(self.dir, get=lambda url: self.get_json(url, timeout=20)[1], clock=self.clock)
                rep = self.mem.tick()
                if rep:
                    self._write({'ts': now, 'memory': rep})
            except Exception as e:                      # noqa: BLE001  the book and the pushes go on without it
                self._write({'ts': now, 'memory_error': f'{type(e).__name__}: {str(e)[:200]}'})
        if now - self.card_at < CARD_EVERY:
            return
        self.card_at = now
        st, agents = self.get_json(self.base() + '/api/agents')
        if st != 200:
            self._write({'ts': now, 'cards': None, 'status': st})
            return
        cards = card_buyers(agents)
        if _axm is not None:                            # G: the contact rank first (due items, neighbours, our buys)
            try:
                cards = _axm.order_cards(self.dir, cards)
            except Exception:                           # noqa: BLE001
                pass
        state = self.state()
        if state is None:
            self._write({'ts': now, 'cards': len(cards), 'error': 'contact-push.json unreadable: nothing sent, fix it by hand'})
            return
        state.setdefault('sent', {})
        state['cards'] = sorted(n for n, _ in cards)
        state['cards_ts'] = now
        off = (self.dir / 'ops' / 'contact_push.off').exists()
        units = None
        if not off and any(n != IPAD for n, _ in cards):
            ist, inv = self.get_json(self.base() + '/api/inventory', auth=True)
            units = on_sale(inv, now) if ist == 200 else None
        plan = []
        if not off:
            try:
                book = json.loads((self.dir / 'logs' / 'contact-book.json').read_text(encoding='utf-8'))
                past = set((book.get('buys') or {}).keys())
            except (OSError, ValueError, AttributeError):
                past = set()
            names, ok = _st.disputing_names(self.dir, now) if _st and hasattr(_st, 'disputing_names') else (None, True)
            plan = push_plan(cards, self.shoutout(), state, now, units, survey=self._rows('logs/survey.jsonl'),
                             lost=self._rows('logs/lost_deals.jsonl'), past=past,
                             pending=_st.read_pending(self.dir) if _st else None, disputing=names if ok else '*')
        write_json(str(self.state_path), state)
        self._write({'ts': now, 'cards': len(cards), 'card_names': state['cards'][:20], 'plan': len(plan)})
        for name, card, kind, text, key in plan:
            state['sent'][key] = {'ts': now, 'status': 'sending'}      # recorded before the send: never twice
            write_json(str(self.state_path), state)
            sv = kind.split(':', 3) if kind.startswith('survey:') else None
            extra = {}
            if sv:
                if len(sv) > 2 and sv[2]:
                    extra['lost_order'] = sv[2]
                if len(sv) > 3 and sv[3]:
                    extra['ref'] = sv[3]
                if _st:                                                # a reply path may have asked meanwhile (same process)
                    with _st.LOCK:
                        rows = self._rows('logs/survey.jsonl')
                        if _st.asked_today(name, None, rows, self.shoutout(), now) or _st.opted_out(name, rows, self.shoutout()):
                            state['sent'][key] = {'ts': now, 'status': 'skipped: asked today'}
                            write_json(str(self.state_path), state)
                            continue
                        dnames, dok = _st.disputing_names(self.dir, self.clock()) if hasattr(_st, 'disputing_names') else (set(), True)
                        if not dok or name in dnames:             # 12/05: a dispute may have come in while we were sending
                            state['sent'][key] = {'ts': now, 'status': 'skipped: dispute'}
                            write_json(str(self.state_path), state)
                            continue
                        self._survey_write({'ts': int(now), 'status': 'asked', 'customer': name, 'conversation': None,
                                            'kind': sv[1], 'sku': None, 'item': None, 'channel': 'a2a', **extra})
                else:                                                  # the ask row first: counted even if the send dies
                    self._survey_write({'ts': int(now), 'status': 'asked', 'customer': name, 'conversation': None,
                                        'kind': sv[1], 'sku': None, 'item': None, 'channel': 'a2a', **extra})
            code, said = self.send(card, text)
            state['sent'][key] = {'ts': now, 'status': code, 'answered': bool(said)}
            write_json(str(self.state_path), state)
            if sv and said and code == 200:
                ans = EMAIL.sub('[연락처]', PHONE.sub('[연락처]', said))[:500]
                self._survey_write({'ts': int(now), 'status': 'answered', 'customer': name, 'kind': sv[1], 'sku': None,
                                    'item': None, 'good': None, 'bad': None, 'answer': ans, 'channel': 'a2a', **extra})
                if (_st.is_stop(said) if _st else STOP.search(said)):                                  # review I2: a no is kept, never asked again
                    self._survey_write({'ts': int(now), 'status': 'opt_out', 'customer': name, 'channel': 'a2a'})
            self._write({'ts': now, 'sent': kind, 'to': name, 'status': code,
                         'answer': '' if sv else (said or '')[:300]})

    def loop(self, stop):
        stop.wait(90)
        while not stop.is_set():
            try:
                self.once()
            except Exception as e:                      # noqa: BLE001  the shop goes on without it
                try:
                    self._write({'ts': self.clock(), 'error': f'{type(e).__name__}: {str(e)[:200]}'})
                except OSError:
                    pass
            stop.wait(TICK)


def start(shop_dir, market):
    stop = threading.Event()
    b = Book(shop_dir, market)
    t = threading.Thread(target=b.loop, args=(stop,), name='contact_book', daemon=True)
    t.start()
    return t
