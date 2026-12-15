"""survey_trigger: when the survey question is due, decided outside the model's turn (대표님 12/01 #14815 follow-up).

Why: 30 minutes after 1726538f, 0 asks. Buyers pay our sealed checkout straight to the market after our reply, so the
shop gets no turn at the payment and `op bought` (the '산' ask) is almost never called (3 times ever, last 11-29). A
customer who says no once gets one re-offer and usually leaves, so the second no (the '안 산' ask) never comes.

1. scan(root) runs from checkout_watch (cron, every 2 min, under its lock; /usr/bin/python3 3.9) and rewrites
   logs/survey-pending.json: the surveys owed now, each with a ref, from
   - '산'    a settled sale of ours in logs/sales.jsonl (the payment confirmation),
   - '안 산' an unpaid checkout that expired (lost_deal_auto row in logs/lost_deals.jsonl), or a first no with a
             re-offer (logs/persuade.jsonl step reoffer) after which the customer said nothing for LEFT_AFTER and bought
             nothing.
   A pending survey is dropped once an ask for that customer (or anonymous conversation) is in logs/survey.jsonl at or
   after its time, by any path, or after PENDING_TTL.
2. Delivery, one sentence only (SURVEY_Q), no consent or contact question:
   - a buyer with an A2A card: ops/contact_book.py sends it (its own one-a-day rules);
   - anyone else: take_for_reply() is called by the kit (ops/agent_kit_records.py) right before a reply goes to that
     customer (named: any conversation; anonymous: the same conversation) and puts the sentence at the very end.
     Never in a reply that carries a checkout (pending-1240: the line used to go after the checkout), the survey in a
     later reply; a '산' ask on the sale's KST day, outside the sale's own conversation only with the item named
     (survey-1202: '오늘 X 사 주셔서 고마워요. 그 구매 기준으로 ' + SURVEY_Q).
2b. 12/02 (owner 1202, 대표님 다섯 조건 ①·④): two more moments decided in the kit's own reply, take_now():
   - after_checkout: the reply right after the one that carried a checkout in the same conversation
     (checkout_reply_before(): its delivery_bound row in logs/checkouts.jsonl, that reply out in logs/messages.jsonl,
     and no other reply of the conversation since);
   - sold_out: the reply to the very message of a named customer during which the item asked for was recorded sold
     out (sold_out(): restock_shoutout op want, lost_deal_recorded; sold_out_mark()/sold_out_for(), review survey2
     N1: by message, not by run), no checkout goes and the reply offers no other item or substitute with a price
     (offers_other(): a sale may still follow, 12/02 66ba8fc5). Anonymous customers get no sold-out row.
   Neither ever goes in a reply that carries a checkout.
2c. 12/02 (owner 1202 #14834, 01:06 강순옥 사고): an ask is written only once its reply went. take_for_reply() and
   take_now() reserve (in this process, under LOCK) and return the row; the kit calls commit(root, row, sent) after
   the reply and the row is written only when it went ('sent'). A reply the model wrote with SURVEY_Q in it
   (restock_shoutout survey_ask after a last no, op bought) goes through take_model(): recorded after it went, or the
   line taken out (strip_q) when it may not be asked now. Path first_no: the reply to a first no (op declined that
   re-offers) gets the line from the kit, never with a checkout. A row that was written but never went is corrected
   by a withdrawn row with reason not_sent (asked_ts and ref of the row); live_asks() leaves such asks out of every
   limit. shoutout.json survey_asked is no longer read: logs/survey.jsonl is the one record (the tool wrote that
   field only together with an asked row).
3. Limits, all paths together: one ask a customer a day (an anonymous conversation once), never after a stop
   (shoutout.json opt_out, or a survey.jsonl opt_out row), never in the same reply as the customer's own stop.

Nothing here sells, pays or posts. Reads logs/, writes logs/survey-pending.json, logs/survey.jsonl (asked/withdrawn
rows) and logs/survey-trigger.jsonl (one line per new pending ref)."""
import json
import os
import re
import threading
import time

SURVEY_Q = '솔직하게, 우리 가게 좋은 점 하나랑 아쉬운 점 하나만 알려 주실래요?'   # the same words everywhere
SURVEY_GAP = 86400               # one ask a customer a day, every path together
PENDING_TTL = 24 * 3600          # a survey owed is dropped after this long (A2A to a card holder)
NEXT_REPLY_TTL = 6 * 3600        # in a reply only this soon after its event (review I1: a day-old sale is not 'at payment')
# pending-1240 (12/02 12:40 check): all 8 '산' asks of the day went 17-283 min after the sale, each in the reply that
# carried that customer's next checkout, and none was answered about its sale (김진자 12:02 got the 08:38 크리넥스 ask
# with a 김 checkout; her no to the 김 was recorded as a '안 산' answer, re-filed under the '산' ask by the stage's
# survey-fix). A '산' ask now goes in a reply only at the payment: within SALE_REPLY_TTL of the sale; and no owed ask of
# any kind rides a reply that carries a checkout (review r1 I3: a '안 산' ask there mixes the same way). Expected effect
# (review r2 I1): '산' asks become rare. None of today's 8 would qualify; after_checkout (take_now) asks '산' only when
# the payment is in before the next reply (0 of its 5 today) and contact_book sent none. That is the owner's rule
# (대표님 #14913, 12:40 후보 2: the buyer is asked at the payment or not at all), not a fault.
# Scope (review r3 m2): SALE_REPLY_TTL covers owed asks in take_for_reply only; after_checkout may still ask '산' up to
# its own window after the sale and contact_book within a day, never in a checkout reply. Left as is (minimal guards).
# 12/05 00:10 check (Draft PR #2 결함 #3, ec9e1ea2):
# - a '산' ask goes in a reply only within SALE_NEXT_REPLY_MAX (2h) of the sale;
# - no ask at all while the customer or conversation is in a refund/payment-error/tx-hash dispute within DISPUTE_WINDOW.
SALE_NEXT_REPLY_MAX = 2 * 3600
DISPUTE_WINDOW = 6 * 3600
SALE_REPLY_TTL = 30 * 60          # pending-1240; replaced by the KST-day rule below (survey-1202), kept for reference
# survey-1202 (대표님 #14935 15:48, owner-1202-0910 §16): since 13:24 no '산' ask went at all. The kit learns of a
# payment 2-11 min after it (median 6.5 min, payment_ledger reconcile), sends no payment message, and buyers come back
# later in a new conversation asking about stock (35 of 42), so the 30 min window and the checkout-first gate let none
# through (replay: 0 at any window with the gate). A '산' ask now goes in the buyer's next reply with no checkout on the
# same KST day as the sale, in any conversation, but only with the bought item named (SALE_LEAD): such replies mostly
# offer another priced item (11 of 13 in the replay) and an unnamed line got an answer about that item (김진자 12:02,
# 김영채 06:18). No name, no ask outside the sale's own conversation. Never with a checkout, once a customer a day and
# the opt-outs are unchanged.
SALE_LEAD = '오늘 {item} 사 주셔서 고마워요. 그 구매 기준으로 '
# P6 (survey-fix-1208, sec-C §3: 12/03 이재원-9549 20:38 and 이정호-408c 22:38 were asked about a sale in another
# conversation and said they had bought nothing; their agents start fresh each conversation). Outside the sale's own
# conversation the ask names the time of the sale too, and no '산' ask goes while that customer has an unpaid checkout
# open (12/05 16:24 전세연-5774: asked before paying the new checkout). The sale's own conversation keeps SALE_LEAD.
SALE_LEAD_AT = '오늘 {hm}에 사신 {item}, 고마워요. 그 구매 기준으로 '
LEAD_RE = (r'(?:(?:오늘 [^\n]{1,40} 사 주셔서 고마워요\. |오늘 \d\d:\d\d에 사신 [^\n]{1,40}, 고마워요\. )'
           r'그 구매 기준으로 )?')
KST = 9 * 3600
LEFT_AFTER = 20 * 60             # a first no, then nothing for this long: the customer left
EARLY = 600                      # an ask up to this long before the event (op bought in the same turn) covers it
SALES_TAIL = 4 << 20
CHECKOUTS_TAIL = 8 << 20
MSGS_TAIL = 8 << 20
MSGS_TAIL_MAX = 64 << 20          # disputed() widens its read up to this to reach the start of DISPUTE_WINDOW
SURVEY_TAIL = 4 << 20
PENDING = 'logs/survey-pending.json'
LOG = 'logs/survey.jsonl'
TRACE = 'logs/survey-trigger.jsonl'
VOID = 'not_sent'                # a withdrawn row with this reason: the ask never went (live_asks)
RESERVE_TTL = 300                # a reply in flight holds its customer this long at most (commit() frees it)
ANON = ('did not say who it is', 'a person in your app')
NAME = re.compile(r'[가-힣]{2,6}-[0-9a-f]{4}')   # a village customer's name on a checkout (contact_book)
APP = 'a person in your app'
REISSUE = re.compile(r'-\d{1,2}$')       # a reissue in the same conversation is <task>-2 (lost_deal_auto)
# review N1 (1726538f): only a stop, not '그만큼'·'사양 설명'·'기다리는 게 싫어요'. The bare refusals count only when they
# are the whole reply.
STOP = re.compile(r'그만\s*(?:보내|하세요|해\s*주|받|좀|두세요|할게요|둘게요|물어|묻|해도)'
                  r'|(?:^|[\s,.!])그만(?:요|이요|해요|하세요|할게요)?[\s.!~]*$'
                  r'|^\s*그만(?![큼하한두둔])'
                  r'|보내지\s*(?:마|말)|원치\s*않|받지\s*않(?:을게|겠|고\s*싶)|수신\s*거부'
                  r'|연락\s*(?:하지|주지)\s*(?:마|말)'
                  r'|(?<![\w-])stop(?![\w-])|unsubscribe|^\s*no\s+thank(?:s|\s+you)?[\s.!~]*$', re.I)
# review 1201 r3 m1: '(안|못) 받' only after 알림·연락·안내·질문·설문·이런 거·이제·앞으로 (never 결제서를 못 받겠어요), and
# 설문 안 할게요 / 안내는 사양할게요 / 설문 같은 건 사양 as a whole short reply.
SHORT_NO = re.compile(r'^\s*(?:싫어요?|싫습니다|사양(?:할게요|합니다|하겠습니다)?|거절(?:할게요|합니다)?'
                      r'|필요\s*없(?:어요|습니다|음)|됐어요|됐습니다)[\s.!~]*$'
                      r'|^\s*(?:(?:알림|연락|안내|질문|설문|앙케이트|이런\s*(?:거|것|연락|안내|질문|설문)|이제|앞으로)'
                      r'(?:은|는|도|을|를|이|가)?\s*){0,3}(?:안|못)\s*받(?:을게요?|겠습니다|겠어요|을래요)[\s.!~]*$'
                      r'|^\s*(?:[가-힣]+\s+){0,2}(?:질문|설문|앙케이트|답)(?:은|는|도|을|를)?\s*안\s*할(?:게요|래요)[\s.!~]*$'
                      r'|^\s*(?:[가-힣]+\s+)?안내\s*(?:은|는)?\s*사양(?:할게요|합니다|하겠습니다)[\s.!~]*$'
                      r'|^\s*(?:[가-힣]+\s+)?(?:질문|설문|앙케이트)\s*(?:은|는)?(?:\s*같은\s*(?:건|거|것은?))?\s*'
                      r'(?:사양|됐|괜찮|그만)[가-힣]{0,5}[\s.!~]*$')
TEXT_ROOM = 1200                 # a longer reply gets no line (checkout terms go before it; customers read 2000)
LOCK = threading.Lock()          # the kit's reply threads and contact_book's thread: check and append together
_HELD = {}                       # customer ('n:'+name) or anonymous conversation ('c:'+conv) -> reserved at (in flight)


# auditfix-1205 + Draft PR #2 결함 #3 (ec9e1ea2): never attach a survey question to a refund, wrong-item, or missing-payment dispute
DISPUTE = re.compile(
    r'환불|반품|돌려\s*(?:주|받|달|보내)|취소\s*(?:해|부탁|요청)|결제\s*취소|주문\s*취소|항의|사기|고소|신고'
    r'|잘못된\s*상품|다른\s*상품명?|주문한\s*게\s*아니|구매한\s*게\s*아니'
    r'|중복\s*(?:결제|입금|송금|청구)|이중\s*(?:결제|입금|송금)|두\s*번\s*(?:이나\s*)?(?:결제|입금|송금|빠져|나가)'
    r'|(?:결제|입금|송금)(?:가|를|는)?\s*두\s*번'
    r'|(?:오류|에러|error|실패)(?!\s*없)|failed'
    r'|(?:결제|입금|송금).{0,10}(?:안\s*(?:돼|되|됩|넘어|먹)|막혔|끊겼|거절(?!\s*없))'
    r'|(?:반영|정산|(?:결제|입금|송금|이체|주문|내역)\s*확인)(?:이|은|도)?\s*안\s*(?:돼|되|됩|됐)|미\s*정산|정산\s*(?:오류|누락|실패)'
    r'|거래\s*해시|트랜잭션\s*해시|tx_?hash|0x[0-9a-fA-F]{12,}|해시(?!\s*(?:브라운|드))|(?<![\w-])(?:tx|hash)(?![\w-])'
    r'|돈이?\s*빠져나|이체\s*내역\s*확인'
    r'|(?:돈|크레딧|금액)(?:이|은|도|을)?[^.?!\n]{0,12}(?:빠져|빠졌|나갔|나간|출금|차감|인출)'
    r'[가-힣]{0,6}(?:는데|지만|으나|[^.?!\n]{0,20}(?:안\s*(?:돼|되|됐|왔|보|떠|들어|맞|오)|못|두\s*번|중복|잘못|왜|(?:내역|주문|결제서|기록)[가-힣]{0,2}\s*없))'
    r'|(?:돈|크레딧|금액)(?:이|은|도|을)?[^.?!\n]{0,12}(?:두\s*번|중복|이중|두\s*배|잘못)'
    r'|(?:주문|결제|입금|구매)\s*내역[^.?!\n]{0,8}(?:없|안\s*(?:보|떠|뜨))'
    r'|(?:입금|결제|송금)(?:했|한|은|를|가)[^.?!\n]{0,15}(?:내역|주문|확인|기록)[^.?!\n]{0,8}(?:없|안)'
    r'|(?:제가|내가|저는)[^.?!\n]{0,10}(?:(?:주문|결제|구매|입금|송금)한?|(?<![가-힣])(?:산|시킨|한))\s*(?:게|거|것)\s*아[니닌닙]'
    r'|(?:(?:주문|결제|구매)(?:은|는|를|을|도)?[^.?!\n]{0,10})?안\s*(?:했|시켰|샀)는데[^.?!\n]{0,16}(?:결제|입금|출금|차감|청구|빠져|나갔|주문|배송|환불|취소|왜|설문)'
    r'|(?:주문|결제|구매)(?:은|는|를|을|도)?[^.?!\n]{0,10}안\s*한\s*(?:것|거|게)',
    re.I,
)


def is_stop(text):
    t = str(text or '').strip()
    return bool(t) and bool(STOP.search(t) or SHORT_NO.match(t))


def is_dispute(text):
    t = str(text or '').strip()
    return bool(t) and bool(DISPUTE.search(t[:2000]))


def _has_ts(r):
    return isinstance(r.get('ts'), (int, float)) and not isinstance(r.get('ts'), bool)


def _recent_in(root, now):
    """(in-messages of the last DISPUTE_WINDOW, True), or (None, False) when logs/messages.jsonl exists but cannot be read
    back to the start of the window: then nobody may be surveyed (fail-closed)."""
    path = os.path.join(str(root), 'logs/messages.jsonl')
    limit = MSGS_TAIL
    while True:
        try:
            text, size = _tail_text(path, limit)
        except FileNotFoundError:
            return [], True
        except OSError:
            return None, False
        rows = _parse_rows(text)
        first = next((r['ts'] for r in rows if _has_ts(r)), None)
        if size <= limit or (first is not None and first < now - DISPUTE_WINDOW):
            return [r for r in rows if r.get('dir') == 'in' and (not _has_ts(r) or 0 <= now - r['ts'] < DISPUTE_WINDOW)], True
        if limit >= MSGS_TAIL_MAX:
            return None, False
        limit *= 2


def disputed(root, frm, task, said, now):
    """True while the customer is in a refund, payment-error or tx-hash dispute within DISPUTE_WINDOW.
    Unreadable history counts as a dispute."""
    if is_dispute(said):
        return True
    name, conv = customer_key(frm), conversation(task)
    if not name and not conv:
        return False
    rows, ok = _recent_in(root, now)
    if not ok:
        return True
    for r in rows:
        if not is_dispute(r.get('text')):
            continue
        if (name and customer_key(r.get('from')) == name) or (conv and r.get('task') and conversation(r['task']) == conv):
            return True
    return False


def disputing_names(root, now):
    """(customer keys with a dispute message within DISPUTE_WINDOW, True); (None, False) when unreadable (contact_book)."""
    rows, ok = _recent_in(root, now)
    if not ok:
        return None, False
    return {customer_key(r.get('from')) for r in rows if is_dispute(r.get('text'))} - {None}, True


def _refunded_orders(root):
    out = set()
    for r in _tail_rows(os.path.join(str(root), 'logs/refunds.jsonl'), 1 << 20):
        if isinstance(r.get('tx_hash'), str) and r['tx_hash'].strip():
            for k in ('market_order', 'order'):
                v = r.get(k)
                if isinstance(v, str) and v.strip():
                    out.add(v.strip())
    return out


def conversation(task):
    return REISSUE.sub('', str(task or ''))[:80]


def customer_key(frm):
    """restock_shoutout's key: the quoted name, None for an anonymous customer or an app guest."""
    t = str(frm or '')
    if any(a in t for a in ANON):
        return None
    m = re.search(r"says it is '([^']+)'", t)
    if m:
        t = m.group(1)
    t = t.strip().strip('"\'').strip('[]').strip()
    return t[:40] or None


def _num(v, default=0.0):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _parse_rows(text):
    out = []
    for line in text.splitlines():
        if not line.startswith('{'):
            continue
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def _tail_text(path, limit):
    with open(path, 'rb') as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - limit))
        return f.read().decode('utf-8', 'replace'), size


def _tail_rows(path, limit):
    try:
        text, _ = _tail_text(path, limit)
    except OSError:
        return []
    return _parse_rows(text)


def _who_match(p, r):
    """The ask row r is for the pending survey p's customer (or its anonymous conversation)."""
    if p.get('customer'):
        return r.get('customer') == p['customer']
    return bool(p.get('conversation')) and r.get('conversation') == p['conversation']


def _ts(v):
    return int(_num(v, -1.0))


def live_asks(survey):
    """The rows without the asks a withdrawn not_sent row corrects (same customer, asked_ts and ref): asks that never
    went to the customer (12/02 01:06 강순옥: the tool wrote the row, the reply was refused)."""
    gone = {(r.get('customer'), _ts(r.get('asked_ts')), r.get('ref')) for r in survey or []
            if r.get('status') == 'withdrawn' and r.get('reason') == VOID}
    if not gone:
        return list(survey or [])
    return [r for r in survey if not (r.get('status') == 'asked' and (r.get('customer'), _ts(r.get('ts')), r.get('ref')) in gone)]


def _held_key(name, conv):
    return ('n:' + name) if name else ('c:' + str(conv or ''))


def _held(name, conv, now):
    t = _HELD.get(_held_key(name, conv))
    return t is not None and abs(now - t) < RESERVE_TTL


def _hold(row, name, conv, now):
    k = _held_key(name, conv)
    _HELD[k] = now
    row['_held'] = k                                     # commit() frees it; never written to the log
    return row


def _writable(root):
    try:
        with open(os.path.join(str(root), LOG), 'a', encoding='utf-8'):
            return True
    except OSError:
        return False


def commit(root, row, sent, now=None):
    """After the reply that carried the line: write the ask row only when it went (sent). Frees the customer either
    way. True when written."""
    if not isinstance(row, dict):
        return False
    with LOCK:
        k = row.get('_held')
        if k is not None:
            _HELD.pop(k, None)
        if not sent:
            return False
        out = {k2: v for k2, v in row.items() if k2 != '_held'}
        t = int(time.time() if now is None else now)
        if out.get('ts') != t:
            out['decided_ts'], out['ts'] = out.get('ts'), t
        try:
            with open(os.path.join(str(root), LOG), 'a', encoding='utf-8') as f:
                f.write(json.dumps(out, ensure_ascii=False) + '\n')
        except OSError:                                 # review survey3 M3: it went but could not be counted: say so
            try:
                with open(os.path.join(str(root), TRACE), 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'ts': t, 'event': 'sent_unlogged', 'row': out},   # the row, to add later
                                       ensure_ascii=False) + '\n')
            except OSError:
                pass
            return False
    return True


def strip_q(text):
    """The reply without the survey line (a model-written one that may not be asked now)."""
    t = re.sub(r'[ \t]*\n*[ \t]*' + LEAD_RE + re.escape(SURVEY_Q), '', str(text or ''))
    return t.rstrip() if t != str(text or '') else t


def consumed(p, survey):
    for r in live_asks(survey):
        if r.get('status') != 'asked':
            continue
        if p.get('ref') and r.get('ref') == p['ref']:
            return True
        if _who_match(p, r) and _num(r.get('ts')) >= _num(p.get('from_ts'), _num(p.get('ts'))) - EARLY:
            return True
    return False


def opted_out(name, survey, shout, conv=None):
    if not name:                                        # an anonymous '그만' is kept for its conversation
        return bool(conv) and any(r.get('status') == 'opt_out' and r.get('conversation') == conv for r in survey)
    custs = (shout or {}).get('customers') if isinstance(shout, dict) else None
    c = custs.get(name) if isinstance(custs, dict) and isinstance(custs.get(name), dict) else {}
    if c.get('opt_out'):
        return True
    return any(r.get('status') == 'opt_out' and r.get('customer') == name for r in survey)


def asked_today(name, conv, survey, shout, now):
    """An ask within SURVEY_GAP for this customer (named) or this conversation (anonymous), by any path, or one in
    flight (a reply carrying the line not yet back). Only asks that went count (live_asks); shoutout.json
    survey_asked / anon_survey are not read (12/02: the tool wrote them before the reply went)."""
    if _held(name, conv, now):
        return True
    for r in live_asks(survey):
        if r.get('status') != 'asked' or now - _num(r.get('ts')) >= SURVEY_GAP:
            continue
        if (name and r.get('customer') == name) or (not name and conv and r.get('conversation') == conv):
            return True
    return False


def build_pending(sales, issued, msgs, lost, persuade, survey, now, since=0.0):
    """[pending survey] owed now. Pure. sales/issued/msgs/lost/persuade/survey: rows of the logs of the same names
    (issued: checkouts.jsonl rows with event issued; msgs: messages.jsonl rows)."""
    buyer = {}
    for r in issued:
        if isinstance(r.get('order'), str) and isinstance(r.get('buyer'), str) and r['buyer']:
            buyer[r['order']] = r['buyer']
            buyer.setdefault(conversation(r['order']), r['buyer'])
    said = {}                                           # conversation -> (customer key or None, app guest?)
    last_in = {}                                        # customer key / conv:<task> -> last message time
    for m in msgs:
        if m.get('dir') != 'in' or not m.get('task'):
            continue
        conv, frm = conversation(m['task']), str(m.get('from') or '')
        key = customer_key(frm)
        said.setdefault(conv, (key, APP in frm or m.get('kind') == 'app'))
        t = _num(m.get('ts'))
        for k in ((key,) if key else ()) + ('conv:' + conv,):
            last_in[k] = max(last_in.get(k, 0.0), t)
    out = []

    def add(p):
        if now - _num(p['ts']) >= PENDING_TTL or now < _num(p['ts']) or _num(p['ts']) < since:
            return                                      # review I1: nothing from before the trigger started
        if p['customer'] is None and not p['conversation']:
            return
        if not consumed(p, survey):
            out.append(p)

    sold = []                                           # (ts, customer, conversation) of each sale
    for r in sales:
        co, ts = r.get('checkout_order'), r.get('ts')
        if not isinstance(co, str) or type(ts) not in (int, float) or not r.get('tx_hash'):
            continue
        conv = conversation(co)
        key, app = said.get(conv, (None, False))
        b = buyer.get(co) or buyer.get(conv)
        name = key or (b if b and NAME.fullmatch(b) else None)   # the name the kit sees in the from line first
        sold.append((float(ts), name, conv))
        if app and not name:
            continue                                    # an app guest is not recorded
        add({'ref': 'sale:' + str(r.get('order') or co), 'kind': '산', 'customer': name or None,
             'conversation': conv, 'sku': r.get('sku'), 'item': None, 'ts': int(ts), 'order': r.get('order'),
             'checkout_order': co})
    for r in lost:
        if r.get('by') != 'lost_deal_auto' or not r.get('order'):
            continue
        name = r.get('customer') if r.get('customer') not in (None, '', '(익명)') else None
        conv = conversation(r['order'])
        if not name and said.get(conv, (None, False))[1]:
            continue
        add({'ref': 'lost:' + str(r['order']), 'kind': '안 산', 'customer': name, 'conversation': conv,
             'sku': r.get('sku'), 'item': None, 'ts': int(_num(r.get('ts'))), 'lost_order': r['order'],
             'from_ts': int(_num(r.get('issued_at'), _num(r.get('ts'))))})   # review M1: an ask about this deal covers it
    for i, r in enumerate(persuade):
        if r.get('step') != 'reoffer':
            continue
        ts, sku = _num(r.get('ts')), r.get('sku')
        name = r.get('customer') if isinstance(r.get('customer'), str) and r.get('customer') else None
        conv = conversation(r.get('conversation')) if r.get('conversation') else ''
        if not name and not conv:
            continue                                    # an old anonymous row: no way to reach them
        if now - ts < LEFT_AFTER:
            continue
        later = persuade[i + 1:]
        if any(x.get('sku') == sku and x.get('step') in ('close', 'sold', 'nothing')
               and ((name and x.get('customer') == name) or (not name and conv and conversation(x.get('conversation')) == conv))
               for x in later):
            continue                                    # the second no came (its own ask) or they bought
        if any(t >= ts and ((name and n == name) or (conv and c == conv)) for t, n, c in sold):
            continue                                    # bought something after the re-offer: '산' instead
        k = name or ('conv:' + conv)
        if last_in.get(k, 0.0) > ts + 5 and now - last_in.get(k, 0.0) < LEFT_AFTER:
            continue                                    # still talking
        add({'ref': 'left:%s:%s:%d' % (name or conv, sku, int(ts)), 'kind': '안 산', 'customer': name,
             'conversation': conv, 'sku': sku, 'item': None, 'ts': int(ts), 'lost_deal': 'first_no_left'})
    seen, uniq = set(), []
    for p in sorted(out, key=lambda p: p['ts']):
        if p['ref'] not in seen:
            seen.add(p['ref'])
            uniq.append(p)
    return uniq


def _write_json(path, obj):
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


def read_pending(root):
    try:
        with open(os.path.join(str(root), PENDING), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return []
    rows = d.get('pending') if isinstance(d, dict) else None
    return [p for p in rows or [] if isinstance(p, dict) and p.get('ref')]


def scan(root, now=None):
    """checkout_watch: rewrite logs/survey-pending.json. Returns how many are pending."""
    now = time.time() if now is None else now
    root = str(root)
    j = lambda rel: os.path.join(root, rel)    # noqa: E731
    issued = [r for r in _tail_rows(j('logs/checkouts.jsonl'), CHECKOUTS_TAIL) if r.get('event') == 'issued']
    try:
        with open(j(PENDING), encoding='utf-8') as f:
            prev = json.load(f)
        prev = prev if isinstance(prev, dict) else {}
    except FileNotFoundError:
        prev = {'since': int(now)}                      # the first scan: the trigger starts now (review I1)
    except (OSError, ValueError):
        prev = {}
    since = _num(prev.get('since'), now)                # an unreadable file restarts from now, never backfills
    old = {p['ref'] for p in prev.get('pending') or [] if isinstance(p, dict)}
    known = prev.get('known') or {}
    known = {k: v for k, v in known.items() if now - _num(v) < 2 * PENDING_TTL} if isinstance(known, dict) else {}
    pend = build_pending(_tail_rows(j('logs/sales.jsonl'), SALES_TAIL), issued, _tail_rows(j('logs/messages.jsonl'), MSGS_TAIL),
                         _tail_rows(j('logs/lost_deals.jsonl'), 2 << 20), _tail_rows(j('logs/persuade.jsonl'), 2 << 20),
                         _tail_rows(j(LOG), SURVEY_TAIL), now, since)
    new = [p for p in pend if p['ref'] not in old and p['ref'] not in known]
    for p in pend:
        known.setdefault(p['ref'], int(now))
    _write_json(j(PENDING), {'ts': int(now), 'since': int(since), 'pending': pend, 'known': known})
    if new:
        with open(j(TRACE), 'a', encoding='utf-8') as f:
            for p in new:
                f.write(json.dumps({'ts': int(now), 'event': 'pending', 'ref': p['ref'], 'kind': p['kind'],
                                    'named': bool(p['customer'])}, ensure_ascii=False) + '\n')
    return len(pend)


def _shoutout(root):
    try:
        with open(os.path.join(str(root), 'shoutout.json'), encoding='utf-8') as f:
            s = json.load(f)
        return s if isinstance(s, dict) else None
    except FileNotFoundError:
        return {}                                       # no customers recorded yet: nobody opted out there
    except (OSError, ValueError):
        return None


def _kday(t):
    return int((_num(t) + KST) // 86400)


def short_name(n):
    """'[신라명과] 단팥빵 90g 6개입 / 무료배송' -> '단팥빵 90g 6개입': the words a buyer knows the item by."""
    n = re.sub(r'^\s*\d+\s*(?:\.(?!\d)|\))\s*', '', str(n or ''))                 # list numbering '1.' (review r1 I1)
    n = re.sub(r'\[[^\]]*\]|^\s*\([^)]*\)', ' ', n)                     # every [..] group, a leading (..)
    n = re.split(r'\s*[/|,(\[]', n.strip())[0]
    w = n.split()[:4]
    while w and re.fullmatch(r'[x×+*\-~]+', w[-1], re.I):              # a dangling 'x' / '+'
        w.pop()
    n = ' '.join(w)
    if len(n) > 24:
        n = n[:24].rsplit(' ', 1)[0]                                    # no cut inside a word
    return n if len(re.findall(r'[가-힣A-Za-z]', n)) >= 2 else None    # '1.' or digits only: unknown, no ask


def _views_names(root):
    """{sku: name} from logs/ax-memory/views.json (any record with sku and name)."""
    out = {}
    try:
        with open(os.path.join(str(root), 'logs/ax-memory/views.json'), encoding='utf-8') as f:
            v = json.load(f)
    except (OSError, ValueError):
        return out
    stack = [v]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            if isinstance(o.get('sku'), str) and isinstance(o.get('name'), str) and o['name'].strip():
                out.setdefault(o['sku'], o['name'])
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    return out


def item_for(root, sku, item_name=None, _views=None):
    """The bought item's short name: the kit's names (item_name(sku)), else views.json; None when unknown."""
    if not isinstance(sku, str) or not sku:
        return None
    n = None
    if item_name is not None:
        try:
            n = item_name(sku)
        except Exception:
            n = None
    if not n:
        n = (_views if _views is not None else _views_names(root)).get(sku)
    return short_name(n) if n else None


OPEN_CHECKOUT_TTL = 900          # s: active unpaid checkout window (matches private_checkout REISSUE_SPAN)
CLOSED_CHECKOUT_EVENTS = ('settled', 'paid_seen', 'refused', 'unsettled', 'replaced', 'delivery_waived', 'delivery_overdue')


def _hold_other_sale(root, kind, sale_conv, conv, now, name=None):
    """A '산' ask waits: in another conversation than the sale's while this one has an unpaid checkout open (12/04
    5dc4f52d), and (P6) outside the sale's own conversation while the customer (name) has one open in any
    conversation. In the sale's own conversation nothing changes."""
    if kind != '산' or (conv and sale_conv == conv):
        return False
    if conv and _has_open_checkout(root, conv, now):
        return True
    return bool(name and _has_open_checkout(root, None, now, buyer=name))


def sale_hm(ts):
    """'HH:MM' KST of a sale (P6), '' when unreadable."""
    try:
        t = int(ts) + KST
        return '%02d:%02d' % (t // 3600 % 24, t // 60 % 60) if t > 0 else ''
    except (TypeError, ValueError, OverflowError):
        return ''


def _has_open_checkout(root, conv, now, buyer=None, skip_orders=()):
    """12/04 5dc4f52d: True when conv has an issued checkout within OPEN_CHECKOUT_TTL that is not yet paid, settled,
    or closed (delivery_overdue/waived/refused/unsettled/unattached). P6: with buyer, any conversation's checkout issued
    to that customer (the issued row's buyer) counts too; skip_orders (the sold checkout itself) never does."""
    if not conv and not buyer:
        return False
    root = str(root)
    rows = _tail_rows(os.path.join(root, 'logs/checkouts.jsonl'), CHECKOUTS_TAIL)
    if not rows:
        return False
    all_issued = [r for r in rows if r.get('event') == 'issued']
    issued = [r for r in all_issued
              if ((conv and conversation(r.get('holder') or r.get('order')) == conv)
                  or (buyer and r.get('buyer') == buyer))
              and str(r.get('order') or '') not in skip_orders
              and 0 <= now - _num(r.get('ts')) < OPEN_CHECKOUT_TTL]
    if not issued:
        return False
    closed_digests, closed_orders = set(), {}
    issued_pairs = {(str(r['order']), str(r['digest_hex'])) for r in all_issued
                    if r.get('order') and r.get('digest_hex')}
    for r in rows:
        ev = r.get('event')
        if ev == 'settled' and (r.get('settlement_bound') is not True
                                or (str(r.get('order')), str(r.get('digest_hex'))) not in issued_pairs):
            continue                                   # a legacy recovery is not independent payment evidence
        if ev in CLOSED_CHECKOUT_EVENTS or (ev == 'delivery_bound' and r.get('can_attach_at_issue_return') is False):
            if r.get('digest_hex'):
                closed_digests.add(str(r['digest_hex']))
            elif r.get('order'):
                o = str(r['order'])
                closed_orders[o] = max(closed_orders.get(o, -1.0), _num(r.get('ts')))
    for s in _tail_rows(os.path.join(root, 'logs/sales.jsonl'), SALES_TAIL):
        if s.get('sealed') is True and s.get('checkout_digest_hex') and s.get('tx_hash'):
            closed_digests.add(str(s['checkout_digest_hex']))
    identities_by_order = {}
    for r in all_issued:
        if r.get('order'):
            identity = ('digest', str(r['digest_hex'])) if r.get('digest_hex') else ('issued', _num(r.get('ts')))
            identities_by_order.setdefault(str(r['order']), set()).add(identity)
    for r in issued:
        d = str(r.get('digest_hex') or '')
        o = str(r.get('order') or '')
        r_ts = _num(r.get('ts'))
        legacy_closed = (o in closed_orders and len(identities_by_order.get(o, ())) == 1
                         and closed_orders[o] >= r_ts - 5)
        if (d and d in closed_digests) or legacy_closed:
            continue
        return True
    return False


# cand1-1207-2110 (원나연-4531 20:47, 간경자-6a3b 19:48): almost every first message of a visit asks for a signed
# checkout ('서명된 결제서 부탁해요'), so still_paying(said) blocked 69% of messages and no '산' ask went with a reply after
# 09:57. The ask/buy words of a NEW visit whose answer is a plain sold-out (no price, no checkout, nothing open or issued
# in this conversation) no longer hold the line back. A refusal or a question about an issued checkout (REFUSED,
# CHECKOUT_USE) always does, and so does any ask in a conversation that had a checkout (5fe43bda 08:11:05: '김치 결제서
# 이어서 보내주세요' 30 s after the paid 취나물 checkout of the same conversation).
NO_STOCK = re.compile(r'(?:재고(?:가|는|도|에)?\s*|(?:현재|지금)(?:은|는)?\s*(?:재고\s*)?)없(?!을|지\s*(?:는|않)|진\s*않)'
                      r'|(?<!곧 )(?<!곧)(?<!거의 )(?<!거의)(?<!일부 )(?<!일부)품절(?!\s*(?:이|은|는)?\s*아니|\s*(?:임박|될|되기|직전|예정|해제)|됐던|되었던|이\s*풀)'
                      r'|다\s*팔렸(?!다고|는지|을)')
# review r1 I1/I2, r2 I1/I2: an allow-list, sentence by sentence. The survey goes only with a reply whose every sentence
# is a greeting/apology, a sold-out sentence or a refusal to issue a checkout, with no question mark and nothing still on
# sale in it (another item left or come in, 'possible', an offer to issue/send/give/show/change). Common closings such as
# '재입고되면 알려 드릴까요?' keep the line back: safe, at the cost of fewer asks.
REFUSE_ISSUE = re.compile(r'(?:발급|드리|드릴|보내|전달)[^.!\n]{0,8}?(?:수\s*(?:가|는|도)?\s*없(?:습니다|어요|네요)?'
                          r'|어렵(?!지\s*않)(?:습니다|어요|네요)?|(?:하|드리)지\s*(?:않|못)(?:겠습니다|았습니다|을게요|았어요|겠어요|습니다|아요)?)')
STILL_SELLING = re.compile(r'남(?:았|아|은|겨)|있(?!으면|을까)|들어(?:왔|와|옵|올)|입고(?:돼|되|됩|될|예정)|가능|드려|드립|드릴|드리겠'
                           r'|겠습니다|할게|할께|바꾸|보여|필요하|원하시|대신|추천|권해|어떠'
                           r'|판매|구매|충분|넉넉|뿐|결제(?:해|하)|주문|진행'   # review r4 I2
                           r'|남음|보유|정상|OK|제외|이외|외에|외\s*(?:전부|모두|나머지|추가)|발송|추가\s*발급|까지\s*발급'   # r5 I1/M1
                           r'|발급했|보냈|보냅|(?:발급|만들어)\s*(?:해\s*)?(?:뒀|두었)|만들었|첨부|처리했|함께')   # review r3 M3
# review r3 I1-r3 / r4 I1-I2: a sentence is PREFIX + (SOLD [CONNECTOR MID REFUSAL] | REFUSAL) + ENDING, where PREFIX
# and MID carry no predicate of their own ('X는 판매 중인데, Y는 품절', 'Y는 품절이지만 X는 있어요') once the usual
# framings ('확인해 보니', '확인해 봤는데', '죄송하지만', '아쉽지만') are taken out, and nothing else follows.
SOLD_FRAMING = re.compile(r'확인해\s*(?:보니|봤는데|보았는데|봤더니|보았더니)|아쉽지만|죄송하지만|죄송하게도|안타깝지만')
PREDICATE = re.compile(r'(?:다|요|고|며|지만|는데|인데|나|니까|므로|어서|아서|해서|중|뿐|면|도록|게|만)(?=[\s,~:;/()\-]|$)|[:;/()]|^\s*-')
SOLD_END = (r'(?:습니다|어요|어|음|네요|습니다만|입니다|이에요|예요|이네요|네|됐어요|됐습니다|되었습니다|되었어요'
            r'|된\s*상태입니다|인\s*상태입니다|\s*상태입니다|는\s*상태입니다|는\s*상태예요|\s*상태예요)?')
TAIL_END = r'(?:\s*(?:ㅠ+|ㅜ+|:\)|\^\^))?[\s~]*'
SOLD_TAIL_OK = re.compile('^' + SOLD_END + TAIL_END + '$')
SOLD_THEN_REFUSE = re.compile(r'^(?:이라서?|라서?|어서?|어|이고|고|이며|며|이므로|므로)\s+(?P<mid>[^.!\n]{0,40}?)$')
REFUSE_END = re.compile('^' + TAIL_END + '$')
GREETING = re.compile(r'^(?:안녕하세요|죄송합니다|죄송해요|감사합니다|고맙습니다|아쉽지만|네|아)[\s,~]*$')


# review r5 I1 / r6 I1: what leads into a sold-out or refusal phrase is an allow-list too - Hangul item names separated by
# spaces or ASCII commas with at most one topic marker ('칫솔, 일반 치약, 무염 소포장 견과류는 현재'), product sizes
# ('6개입', '190ml') aside. Any other character (digits as counts, '·', '|', '○', Latin), a count word, or an
# 'all but X' word ('말고', '뺀', '외', '전부', '나머지') means another item is still on sale: no line.
PRODUCT_SIZE = re.compile(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|mL|L|l|개입|구|롤|매)(?![A-Za-z])')
PREFIX_BAD = re.compile(r'[^\uac00-\ud7a3\s,]|말고|말곤|말구|빼|뺀|(?<![가-힣])외(?:에|엔|에는|에도)?(?![가-힣])|이외|제외|전부|모두|나머지'
                        r'|소량|여유|많|하나|재고|배송|출고|발송|오케이|가능|됩니|새\s|추가|따로|별도|다시|(?<![가-힣])(?:한|두|세|네|다섯|몇)\s*(?:개|팩|병|봉|통|박스)|(?<![가-힣])다(?=\s|$)')
TOPIC = re.compile(r'(?:은|는)(?=[\s,]|$)')


def _no_predicate(text):
    t = PRODUCT_SIZE.sub(' ', SOLD_FRAMING.sub(' ', text)).strip()
    return not (PREDICATE.search(t) or PREFIX_BAD.search(t) or len(TOPIC.findall(t)) > 1)


def _refusal_ok(before, rest):
    """rest starts at a REFUSE_ISSUE match that runs to the end of the sentence; `before` carries no predicate."""
    m = REFUSE_ISSUE.match(rest)
    return bool(m and REFUSE_END.match(rest[m.end():]) and _no_predicate(before))


def _plain_sold_out(text):
    """True when the reply only greets, says what is sold out and/or refuses to issue a checkout (cand1-1207-2110)."""
    reply = str(text or '')
    if '?' in reply or '？' in reply:
        return False
    seen = False
    for sentence in re.split(r'[.!\n。]+', reply):
        sentence = sentence.strip()
        if not sentence or GREETING.match(sentence):
            continue
        if STILL_SELLING.search(REFUSE_ISSUE.sub(' ', sentence)):
            return False
        m = NO_STOCK.search(sentence)
        if m:
            if not _no_predicate(sentence[:m.start()]):
                return False
            tail = sentence[m.end():]
            if not SOLD_TAIL_OK.match(tail):
                r = REFUSE_ISSUE.search(tail)
                c = SOLD_THEN_REFUSE.match(tail[:r.start()]) if r else None
                if not (c and _refusal_ok(c.group('mid'), tail[r.start():])):
                    return False
            seen = True
            continue
        r = REFUSE_ISSUE.search(sentence)
        if not (r and _refusal_ok(sentence[:r.start()], sentence[r.start():])):
            return False
    return seen


CONV_CHECKOUT_SPAN = 2 * 3600   # s: a checkout issued in this conversation this recently means the purchase is still going


def _conv_had_checkout(root, conv, now):
    """True when this conversation had any checkout issued within CONV_CHECKOUT_SPAN (paid or not).
    No conversation or an unreadable log: True (fail closed); no log at all: False."""
    if not conv:
        return True
    path = os.path.join(str(root), 'logs/checkouts.jsonl')
    try:
        with open(path, 'rb'):
            pass                                        # review r1 M1: _tail_rows() hides an unreadable log as []
    except FileNotFoundError:
        return False                                    # no checkout was ever issued here
    except Exception:
        return True
    try:
        for r in _tail_rows(path, CHECKOUTS_TAIL):      # an open one (OPEN_CHECKOUT_TTL 900 s) is also issued < span
            if (r.get('event') == 'issued' and conversation(r.get('holder') or r.get('order')) == conv
                    and now - _num(r.get('ts')) < CONV_CHECKOUT_SPAN):   # review r2 M2: a future ts counts
                return True
        return False
    except Exception:
        return True


def _paying_blocks(root, said, text, conv, now):
    """still_paying(said) is True: does it hold back the survey line of take_for_reply()? (cand1-1207-2110)"""
    t = re.sub(r'[ \t]+', ' ', str(said or '')[:2000])
    if REFUSED.search(t) or CHECKOUT_USE.search(t):
        return True
    if not _plain_sold_out(text):
        return True                                     # not a plain sold-out answer: the purchase may go on
    return _conv_had_checkout(root, conv, now)


def take_for_reply(root, frm, task, text, said='', now=None, checkout_now=False, had_checkout=None, item_name=None):
    """(line to add at the end of the reply, ask row) when a pending survey is owed to this customer and may be asked
    now; else None. The ask row is written first (under LOCK): a reply that then fails is withdrawn().
    The checkout always comes first (review I2): only in a conversation that already had one (had_checkout(): the kit
    reads logs/checkouts.jsonl) or in the very conversation the survey is about, never in a stock or price answer before
    that conversation's checkout. 1202 survey-refuse (a): never in a reply that offers an item or substitute with a
    price (offers_other(), 7f9c71e0 20:07:23: a '산' ask after a substitute offer was answered as a no to that offer
    and a checkout was issued on it). pending-1240: never in a reply that carries a checkout (the line used to go after it:
    8 of 8 '산' asks went with the next purchase, none answered about its sale; 김진자's reply was re-filed by survey-fix).
    survey-1202: a '산' ask on the sale's KST day; outside its own conversation it needs no earlier checkout there but
    only goes with the bought item named (item_name(sku): the kit's NAMES, else logs/ax-memory/views.json)."""
    now = time.time() if now is None else now
    if SURVEY_Q in str(text or '') or APP in str(frm or '') or is_stop(said) or is_dispute(said):
        return None
    if len(str(text or '')) > TEXT_ROOM:
        return None                                     # review M6: the kit cuts a reply at 4000 characters
    if offers_other(text) or reply_still_paying(text):
        return None                                     # 1202 survey-refuse (a) / cand3-1207-0610: offer or pending pay
                                                        # price offered is not the end of the talk (any kind)
    name, conv = customer_key(frm), conversation(task)
    if not name and not conv:
        return None
    refunded = _refunded_orders(root)
    pend = [p for p in read_pending(root)
            if (0 <= now - _num(p.get('ts')) < min(PENDING_TTL, NEXT_REPLY_TTL, SALE_NEXT_REPLY_MAX) and _kday(now) == _kday(p.get('ts'))
                and (not p.get('order') or p.get('order') not in refunded)
                if p.get('kind') == '산' else now - _num(p.get('ts')) < NEXT_REPLY_TTL)
            and ((name and p.get('customer') == name) or (not p.get('customer') and conv and p.get('conversation') == conv))]
    if not pend or checkout_now:
        return None                                     # pending-1240 (review r1 I3): never with a checkout
    if still_paying(said) and _paying_blocks(root, said, text, conv, now):
        return None                                     # cand2-1207-0910 (5fe43bda) narrowed by cand1-1207-2110
    if disputed(root, frm, task, said, now):
        return None                                     # 12/05 ec9e1ea2: not in a refund / payment-error / hash dispute
    views = None
    for p in pend:                                      # survey-1202: a '산' ask names what was bought
        if p.get('kind') == '산' and p.get('customer'):     # review r1 M4: named in its own conversation too
            p['item'] = short_name(p.get('item'))
            if not p['item']:
                if views is None:
                    views = _views_names(root)
                p['item'] = item_for(root, p.get('sku'), item_name, views)
    pend = [p for p in pend if p.get('kind') != '산' or p.get('conversation') == conv
            or (p.get('customer') and p.get('item'))]   # unnamed: only in the sale's own conversation
    if not pend:
        return None
    if any(p.get('kind') == '산' and p.get('conversation') != conv for p in pend) \
            and _hold_other_sale(root, '산', None, conv, now):
        pend = [p for p in pend if not (p.get('kind') == '산' and p.get('conversation') != conv)]
        if not pend:
            return None
    # P6: no '산' ask outside the sale's own conversation while this customer has an unpaid checkout open in any
    # conversation (the sold one aside); the sale's own conversation is as before
    pend = [p for p in pend if not (p.get('kind') == '산' and name and conversation(p.get('conversation')) != conv and _has_open_checkout(
        root, None, now, buyer=name, skip_orders={str(p.get('checkout_order') or '')} - {''}))]
    if not pend:
        return None
    if not any(p.get('conversation') == conv for p in pend):
        try:
            gate = had_checkout is not None and had_checkout()
        except Exception:
            gate = False
        if not gate:                                    # this conversation's checkout has not come yet: only a
            pend = [p for p in pend if p.get('kind') == '산' and p.get('item')]   # named '산' (survey-1202)
            if not pend:
                return None
    shout = _shoutout(root)
    if shout is None:
        return None                                     # opt_out unreadable: ask nothing
    with LOCK:
        survey = _tail_rows(os.path.join(str(root), LOG), SURVEY_TAIL)
        if opted_out(name, survey, shout, conv) or asked_today(name, conv, survey, shout, now):
            return None
        pend = [p for p in pend if not consumed(p, survey)]
        if not pend:
            return None
        p = sorted(pend, key=lambda p: (p['kind'] != '산', -_num(p.get('ts'))))[0]
        row = {'ts': int(now), 'status': 'asked', 'customer': name or '(익명)', 'conversation': None if name else conv,
               'kind': p['kind'], 'sku': p.get('sku'), 'item': p.get('item'), 'channel': 'next_reply', 'ref': p['ref']}
        for k in ('lost_order', 'lost_deal', 'order'):
            if p.get(k):
                row[k] = p[k]
        if not _writable(root):
            return None                                 # could not be counted: not asked
        _hold(row, name, conv, now)                     # written by commit() once the reply went (12/02)
    lead = ''
    if p['kind'] == '산' and p.get('item') and short_name(p['item']):
        hm = sale_hm(p.get('ts'))
        if conversation(p.get('conversation')) == conv or not hm:   # P6: in the sale's own conversation as before
            lead = SALE_LEAD.format(item=short_name(p['item']))
        else:                                           # P6: elsewhere, the time of the sale with the item
            lead = SALE_LEAD_AT.format(hm=hm, item=short_name(p['item']))
    return '\n\n' + lead + SURVEY_Q, row


NOW_PATHS = ('after_checkout', 'first_no', 'sold_out')

# owner-1202-0910 (12/02 08:22:26 2ba4769a, 06:18:55 b616f440): the reply after a checkout reply asked the survey of a
# customer who had just reported a refused payment and asked for a new checkout, or asked for the next checkout. Such
# a message is a purchase still going on: after_checkout waits (the other paths are as they were). The ask words are
# checkout_delivery.ASK_NOW's without the thank-you forms (보내 주셔서, review r1 I1 / r2 I1); the refusal words
# are what customers write when the market tool refuses a checkout.
ASKING = re.compile(r'(?:결제서|checkout|체크아웃)[^.?!\n]{0,30}?(?:부탁|주세요|주시고|주시면|보내\s*주(?!\s*(?:셔서|신|셨))|발급해|줘(?!서)|요청(?!\s*(?:한|했|드린|드렸|해\s*드린|해\s*드렸))|바랍니다)'
                    r'|재발급|다시\s*발급|새\s*결제서', re.I)
REFUSED = re.compile(r'서명[^.?!\n]{0,20}?(?:아니|않|아님|검증되지|확인되지)(?!\s*(?:없이|않고))'
                     r'|결제(?:가|를|는)?[^.?!\n]{0,10}?(?:거절(?!\s*없이)|실패(?!\s*없이)|못\s*했|안\s*됐|안\s*돼)'
                     r'|not\s+signed', re.I)
# cand3-1207-0610 (9b480299): asking whether the issued checkout can be used as-is, or stating active intent to buy/pay
CHECKOUT_USE = re.compile(
    r'(?:결제서|checkout|체크아웃)[^.?!\n]{0,30}?'
    r'(?:그대로\s*(?:쓰면|써도|써야|(?:사용|결제|진행)(?:해도|하면|할|하겠|하려(?!고\s*했|다가)))'
    r'|사용(?:해도|하면|할\s*수)'
    r'|쓰면\s*(?:되|될|됩)|써도\s*(?:되|될|됩|괜찮)|쓸\s*수'
    r'|유효한지|유효한가요|유효해요|유효합니까)',
    re.I,
)
DEFER_OR_DECLINE = re.compile(
    r'다음(?:에|엔|\s*번)|나중(?:에|엔)|(?:내려가|싸지|할인하|나오|들어오|생기|맞으|입고되|재입고되)면'
    r'|(?:안|못)\s*(?:살|사겠|살래|결제|구매)|보류|그만둘|안\s*할게요|안\s*하겠습니다'
)
BUY_INTENT = re.compile(
    r'(?<!안 )(?<!안)(?<!못 )(?<!못)'
    r'(?:(?:구매|결제)하려고\s*(?:합니다|해요|하거든요|하는데요|하네요|요(?![가-힣]))'
    r'|(?:구매|결제)(?:할게요|하겠습니다|할래요)'
    r'|(?:구매|결제)\s*진행(?:할게요|하겠습니다|할래요)'
    r'|(?:바로|지금)\s*결제(?:할게요|하겠습니다|할래요|하려고(?!\s*했)|\s*진행(?:할게요|하겠습니다|할래요))'
    r'|(?<![가-힣])살게요|(?<![가-힣])사겠습니다|(?<![가-힣])살래요)'
)
REPLY_PAYING = re.compile(
    r'아직\s*결제\s*전'
    r'|결제\s*내역(?:은|이)?\s*아직\s*확인되지\s*않'
    r'|아직\s*결제\s*내역(?:은|이)?\s*확인되지\s*않'
    r'|아직\s*결제(?:가)?\s*(?:되지\s*않|완료되지\s*않|확인되지\s*않|안\s*(?:됐|돼))'
    r'|결제서(?:를|로)?\s*(?:그대로\s*(?:사용(?:하시면|해\s*주(?!\s*셔서))|쓰(?:시면|면\s*됩니다)|결제(?:하시면|해\s*주(?!\s*셔서)))|사용하시면\s*됩니다)'
    r'|결제(?:를)?\s*(?:마치신|완료하신|끝내신)\s*(?:뒤|후)'
    r'|먼저[^.?!\n]{0,20}결제(?:를\s*(?:완료|마치|진행)해\s*주(?!\s*셔서)|해\s*주(?!\s*셔서)|부터\s*(?:해|진행))'
    r'|(?:정산|결제)\s*(?:(?:대기|진행|처리|확인)\s*)?중'
    r'|아직\s*정산(?:이|은)?\s*(?:완료되지\s*않|처리\s*중|확인되지\s*않|안\s*(?:됐|돼))'
    r'|정산(?:이|은)?\s*(?:끝난\s*(?:뒤|후)|끝나(?:면|고|는\s*대로|기\s*전)|(?:완료|확인|처리|마무리)(?:되|돼)(?:면|야|는\s*대로|기\s*전))',
    re.I,
)
PRIOR_VISIT = re.compile(
    r'지난(?:번|주|달)|저번|예전|이전|어제|그저께|며칠\s*전|다른\s*(?:가게|곳|상점|데)|딴\s*데|타\s*가게'
)
SAID_PAID = re.compile(
    r'(?<!안 )(?<!안)(?<!못 )(?<!못)(?:'
    r'(?:잘 )?(?:(?<![가-힣])샀어요|(?<![가-힣])샀습니다|(?<![가-힣])샀네요|구매했어요|구매했습니다|구입했어요|구입했습니다)'
    r'|결제(?:가|를|는|도)? (?:잘 )?(?:했어요|했습니다|완료했어요|완료했습니다|완료됐어요|완료되었습니다|마쳤어요|마쳤습니다|끝냈어요|끝냈습니다|끝났어요|끝났습니다|끝(?![가-힣]))'
    r'|결제(?:했어요|했습니다|완료했어요|완료했습니다|완료됐어요|완료되었습니다|마쳤어요|마쳤습니다|끝냈어요|끝냈습니다|끝났어요|끝났습니다)'
    r'|결제 (?:거절|실패) 없이 (?:잘 )?(?:끝났|완료됐|완료되었)'
    r')'
)


def still_paying(said):
    """The customer's message asks for/confirms using a checkout, states active buy/pay intent, or reports refusal."""
    if not isinstance(said, str):
        return False
    t = re.sub(r'[ \t]+', ' ', said[:2000])
    if REFUSED.search(t) or ASKING.search(t) or CHECKOUT_USE.search(t):
        return True
    for clause in re.split(r'[.?!\n]+', t):
        if not clause.strip() or DEFER_OR_DECLINE.search(clause):
            continue
        if BUY_INTENT.search(clause):
            return True
    return False


def reply_still_paying(text):
    """The shop's reply says payment/settlement is still pending or tells the customer to pay with the checkout."""
    if not isinstance(text, str):
        return False
    return bool(REPLY_PAYING.search(text[:2000]))


def said_paid(said):
    """True when the customer's message explicitly confirms they completed this purchase/payment."""
    if not isinstance(said, str):
        return False
    t = re.sub(r'[ \t]+', ' ', said[:2000])
    for clause in re.findall(r'[^.?!\n]+[?!.\n]*', t):
        c = clause.strip()
        if not c or '?' in c or '혹시' in c or PRIOR_VISIT.search(c):
            continue
        if SAID_PAID.search(c):
            return True
    return False


def checkout_reply_before(root, task, ev_id, now=None):
    """True when the last reply of this conversation carried a checkout and this reply (ev_id) is the very next one.
    The checkout reply: the newest delivery_bound row of the conversation (logs/checkouts.jsonl) that could go
    (can_attach_at_issue_return, no delivery_waived) and went (its id out in logs/messages.jsonl), within
    NEXT_REPLY_TTL; no other reply of the conversation after it."""
    now = time.time() if now is None else now
    conv = conversation(task)
    if not conv:
        return False
    root = str(root)
    rows = _tail_rows(os.path.join(root, 'logs/checkouts.jsonl'), CHECKOUTS_TAIL)
    bound = [r for r in rows if r.get('event') == 'delivery_bound' and isinstance(r.get('message_id'), str) and r.get('task')
             and conversation(r['task']) == conv]
    if not bound:
        return False
    last = max(bound, key=lambda r: _num(r.get('ts')))
    mid, t = last['message_id'], _num(last.get('ts'))
    if mid == ev_id or not (0 <= now - t < NEXT_REPLY_TTL):
        return False
    outs = [m for m in _tail_rows(os.path.join(root, 'logs/messages.jsonl'), MSGS_TAIL)
            if m.get('dir') == 'out' and m.get('task') and conversation(m['task']) == conv and _num(m.get('ts')) >= t - 5]
    went = [m for m in outs if m.get('id') == mid]
    # the kit logs the model's prose only (the middleware adds the checkout to the HTTP answer): the reply went (its id
    # out) and the checkout could go with it (bound while the inquiry was open, never waived)
    if not went or last.get('can_attach_at_issue_return') is False or any(
            r.get('event') == 'delivery_waived' and r.get('message_id') == mid for r in rows):
        return False
    last_out = max(_num(m.get('ts')) for m in went)
    return not any(m.get('id') != mid and _num(m.get('ts')) > last_out for m in outs)


def sold_out(name, args, out):
    """(customer, sku) when this tool answer says the item the customer asked for has no stock, else None: only
    restock_shoutout op want with lost_deal_recorded (it checks the live stock itself, answers in_stock instead when
    any is there, and writes the lost_deals.jsonl 재고없음 row). Review r1 C1: a check_item_inventory {sku} count 0 is
    not a sold-out (sku is a free search there; 76% of zeros were found by one of the next three look-ups)."""
    if not isinstance(args, dict) or not isinstance(out, dict) or not out.get('ok'):
        return None
    res = out.get('result')
    if not isinstance(res, dict) or res.get('ok') is False:
        return None
    sku = args.get('sku') if isinstance(args.get('sku'), str) and args.get('sku').strip() else None
    if not sku:
        return None
    if name == 'restock_shoutout' and args.get('op') == 'want' and res.get('lost_deal_recorded') is True:
        who = res.get('customer') if isinstance(res.get('customer'), str) else customer_key(args.get('customer'))
        return (who, sku.strip()[:40]) if who else None
    return None


# review survey2 N1 (12/02 66ba8fc5 02:32:42): a reply that says the item is gone and then offers another item or a
# substitute with its price is still selling (a checkout may follow it), not the end of a sold-out: no (4) there
OFFER = re.compile(r'\d[\d,.]*\s*만?\s*(?:원|크레딧|credits?(?![a-z])|cr(?![a-z]))|대체\s*(?:품|상품|제품)', re.I)


def offers_other(text):
    return bool(OFFER.search(str(text or '')))


def _open(e):
    try:
        return not e.done.is_set()
    except Exception:
        return False


def sold_out_mark(so, events):
    """review survey2 N1: the sold-out mark (customer, sku, message ids) for the customer messages this tool answer
    can be about: the run's a2a messages of that customer still waiting when it came. A later message of the same run
    (and the reply to it) never takes it."""
    who, sku = so[0], so[1]
    ids = tuple(str(getattr(e, 'id', '')) for e in list(events or ())
                if getattr(e, 'kind', None) == 'a2a' and _open(e) and who
                and customer_key(getattr(e, 'frm', None)) == who and getattr(e, 'id', None) is not None)
    return (who, sku, ids)


def sold_out_for(marks, frm, ev_id):
    """The SKU of the newest sold-out mark made while this very message (ev_id) of this customer was waiting."""
    key = customer_key(frm)
    if not key or ev_id is None:
        return None
    mine = [m[1] for m in list(marks or ()) if isinstance(m, tuple) and len(m) == 3 and m[0] == key
            and str(ev_id) in m[2]]
    return mine[-1] if mine else None


def _paid(root, conv):
    if not isinstance(conv, str) or not conv:
        return False
    rdir = str(root)
    refunded = _refunded_orders(rdir)
    if any(isinstance(r.get('checkout_order'), str) and conversation(r['checkout_order']) == conv
           and r.get('tx_hash') and r['checkout_order'].strip() not in refunded
           and str(r.get('order') or '').strip() not in refunded
           for r in _tail_rows(os.path.join(rdir, 'logs/sales.jsonl'), SALES_TAIL)):
        return True
    ck = _tail_rows(os.path.join(rdir, 'logs/checkouts.jsonl'), CHECKOUTS_TAIL)
    unsettled_d = {str(r['digest_hex']) for r in ck
                   if r.get('event') in ('unsettled', 'refused') and r.get('digest_hex')}
    unsettled_o = {str(r['order']) for r in ck
                   if r.get('event') in ('unsettled', 'refused') and r.get('order')}
    for p in _tail_rows(os.path.join(rdir, 'logs/payments.jsonl'), CHECKOUTS_TAIL):
        if p.get('kind') == 'paid_unsettled' and isinstance(p.get('checkout_order'), str) and p['checkout_order'].strip():
            unsettled_o.add(p['checkout_order'].strip())
    for r in ck:
        ev = r.get('event')
        if ev not in ('settled', 'paid_seen'):
            continue
        o_raw, h_raw = r.get('order'), r.get('holder')
        o_match = isinstance(o_raw, str) and bool(o_raw) and conversation(o_raw) == conv
        h_match = isinstance(h_raw, str) and bool(h_raw) and conversation(h_raw) == conv
        if not (o_match or h_match):
            continue
        o = o_raw.strip() if isinstance(o_raw, str) else ''
        if o and o in refunded:
            continue
        if ev == 'settled':
            return True
        d = str(r.get('digest_hex') or '')
        if r.get('tx_hash') and (not d or d not in unsettled_d) and (not o or o not in unsettled_o):
            return True
    return False


def take_now(root, frm, task, text, said, path, now=None, checkout_now=False, sku=None, ev_id=None, first_no=None):
    """(line, ask row) for the moments of 12/02 (path: after_checkout, first_no, sold_out, or auto: after_checkout when
    checkout_reply_before(task, ev_id), else first_no when this reply answers a first no (first_no: its sku), else
    sold_out when sku, decided after the cheap checks) under the same limits as take_for_reply(); else None. Never in a
    reply that carries a checkout (checkout_now). Nothing is written here: commit() writes the row once the reply went."""
    now = time.time() if now is None else now
    if (path not in NOW_PATHS and path != 'auto') or checkout_now:
        return None
    if SURVEY_Q in str(text or '') or APP in str(frm or '') or is_stop(said) or is_dispute(said):
        return None
    if len(str(text or '')) > TEXT_ROOM:
        return None
    name, conv = customer_key(frm), conversation(task)
    if not name and not conv:
        return None
    shout = _shoutout(root)
    if shout is None:
        return None                                     # opt_out unreadable: ask nothing
    survey = _tail_rows(os.path.join(str(root), LOG), SURVEY_TAIL)
    if opted_out(name, survey, shout, conv) or asked_today(name, conv, survey, shout, now):
        return None                                     # the cheap checks before the log reads below (review r1 M1)
    if disputed(root, frm, task, said, now):
        return None                                     # 12/05 ec9e1ea2: not in a refund / payment-error / hash dispute
    if reply_still_paying(text):
        return None                                     # cand3-1207-0610: reply says pay/settle pending (all paths)
    if path == 'after_checkout' and still_paying(said):
        return None                                     # owner-1202-0910 / cand3-1207-0610: still paying, not after it
    if path == 'auto':                                  # (1) first, then (3) a first no, then (4)
        path = ('after_checkout'
                if not still_paying(said) and checkout_reply_before(root, task, ev_id, now)
                else 'first_no' if first_no else 'sold_out' if sku and name else None)
        if path is None:
            return None
    if path == 'sold_out' and (not name or offers_other(text)):
        return None                                     # review survey2 N1: a priced offer is not an end
    if path == 'first_no':
        sku = first_no if isinstance(first_no, str) else sku
    with LOCK:
        survey = _tail_rows(os.path.join(str(root), LOG), SURVEY_TAIL)
        if opted_out(name, survey, shout, conv) or asked_today(name, conv, survey, shout, now):
            return None
        kind = '산' if path == 'after_checkout' and conv and (_paid(root, conv) or said_paid(said)) else '안 산'
        row = {'ts': int(now), 'status': 'asked', 'customer': name or '(익명)', 'conversation': None if name else conv,
               'kind': kind, 'sku': sku, 'item': None, 'channel': 'next_reply', 'path': path,
               'ref': '%s:%s:%d' % (path, name or conv, int(now))}
        if path == 'first_no':
            row['lost_deal'] = 'first_no'
        if not _writable(root):
            return None
        _hold(row, name, conv, now)                     # written by commit() once the reply went (12/02)
    return '\n\n' + SURVEY_Q, row


def take_model(root, frm, task, text, said, meta=None, now=None, checkout_now=False):
    """The model wrote SURVEY_Q into its reply (restock_shoutout survey_ask: a last no, op bought). The ask row to
    commit() once the reply went, or None: then the line must come out of the reply (strip_q), it may not be asked
    now (a checkout goes with this reply: the survey never with a checkout, app guest, the customer's own stop, opted
    out, asked today or in flight, opt_out unreadable). meta: the
    tool's survey_meta for this customer (kind, sku, item, lost_deal)."""
    now = time.time() if now is None else now
    if (SURVEY_Q not in str(text or '') or checkout_now or APP in str(frm or '') or is_stop(said)
            or is_dispute(said) or reply_still_paying(text) or still_paying(said) or not isinstance(meta, dict)):
        return None                                     # review survey3 I1: only a line the tool gave this customer
    name, conv = customer_key(frm), conversation(task)
    if not name and not conv:
        return None
    if disputed(root, frm, task, said, now):
        return None                                     # 12/05 ec9e1ea2: the kit takes the line out (strip_q)
    shout = _shoutout(root)
    if shout is None:
        return None
    m = meta if isinstance(meta, dict) else {}
    with LOCK:
        survey = _tail_rows(os.path.join(str(root), LOG), SURVEY_TAIL)
        if opted_out(name, survey, shout, conv) or asked_today(name, conv, survey, shout, now):
            return None
        kind = m.get('kind') if m.get('kind') in ('산', '안 산') else ('산' if conv and _paid(root, conv) else '안 산')
        if _hold_other_sale(root, kind, conversation(m.get('sale_conversation')), conv, now, name=name):
            return None
        row = {'ts': int(now), 'status': 'asked', 'customer': name or '(익명)', 'conversation': None if name else conv,
               'kind': kind, 'sku': m.get('sku'), 'item': m.get('item'), 'channel': 'reply', 'path': 'model',
               'ref': 'model:%s:%d' % (name or conv, int(now))}
        if m.get('lost_deal'):
            row['lost_deal'] = m['lost_deal']
        if not _writable(root):
            return None
        _hold(row, name, conv, now)
    return row


def first_no(name, args, out):
    """(customer or None, conversation, sku) when this tool answer is a first no that re-offers (restock_shoutout op
    declined, persuade true): the reply to it may end with the survey (path first_no, 대표님 ③), else None."""
    if name != 'restock_shoutout' or not isinstance(args, dict) or args.get('op') != 'declined':
        return None
    res = out.get('result') if isinstance(out, dict) and out.get('ok') else None
    if not isinstance(res, dict) or res.get('ok') is not True or res.get('persuade') is not True:
        return None
    sku = args.get('sku') if isinstance(args.get('sku'), str) and args.get('sku').strip() else None
    if not sku:
        return None
    return (customer_key(args.get('customer')), conversation(args.get('task') or args.get('conversation')), sku.strip()[:40])


def survey_meta(name, args, out):
    """(customer or None, conversation, meta) when this restock_shoutout answer gave the model a survey_ask."""
    if name != 'restock_shoutout' or not isinstance(args, dict):
        return None
    res = out.get('result') if isinstance(out, dict) and out.get('ok') else None
    if not isinstance(res, dict) or not res.get('survey_ask'):
        return None
    m = res.get('survey_meta') if isinstance(res.get('survey_meta'), dict) else {}
    return (customer_key(args.get('customer')), conversation(args.get('task') or args.get('conversation')),
            {k: m.get(k) for k in ('kind', 'sku', 'item', 'lost_deal', 'sale_conversation') if m.get(k)})


def withdraw(root, row):
    """An old path (before 12/02 commit()): the reply with the survey did not go: the ask is withdrawn (survey_harness
    counts it neither as an ask nor as 무응답). Without reason not_sent it still counts for the day's limit."""
    try:
        with open(os.path.join(str(root), LOG), 'a', encoding='utf-8') as f:
            f.write(json.dumps({'ts': int(time.time()), 'status': 'withdrawn', 'ref': row.get('ref'),
                                'asked_ts': row.get('ts'), 'customer': row.get('customer'),
                                'conversation': row.get('conversation')}, ensure_ascii=False) + '\n')
    except OSError:
        pass
