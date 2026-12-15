"""Survey meta-harness (대표님 12/01 #14815).

Run from checkout_watch (every few minutes). It
1) writes a '무응답' row for every survey ask that got no answer within NO_ANSWER_AFTER, and
2) once a day, or after every BATCH new answers, writes logs/survey-harness/<date>.md: answers by topic
   (가격·재고·응답 속도·결제·품목 구성), the share of useful answers, and the 1-3 strongest improvement
   candidates with samples and numbers. The 3-hour shop review reads that file; a candidate becomes a
   change only through test -> review -> lock -> observe.
Nothing here changes how the shop sells; it only reads and writes logs/.
"""
import json
import os
import re
import sys
import time

NO_ANSWER_AFTER = 2 * 3600
ANSWER_WINDOW = 15 * 60        # s: a customer message this soon after the ask that reads as an answer is the answer
ANSWER_GRACE = 5 * 60          # s: the model records it first (restock_shoutout op survey); after this, the log does
MESSAGES = 'logs/messages.jsonl'
MESSAGES_TAIL = 16 * 1024 * 1024
MATCH_AGE = 2 * 86400          # s: asks older than this are not matched again (scan range, review r1 M7)
ANSWER_CUE = re.compile(r'좋은 ?점|아쉬운 ?점|좋았|아쉬웠|아쉽|불편|만족')
GOOD_CUE = re.compile(r'좋은 ?점|좋았|좋네|좋습|좋아요|만족')
CLAUSE = re.compile(r'[.!?,~\n]+')   # a stop said in one clause of a longer answer (review r1 M2)
BAD_CUE = re.compile(r'아쉬운 ?점|아쉬웠|아쉽|다만|불편')
PHONE = re.compile(r'(?<!\d)(?:0\d{1,2}[- .]?\d{3,4}[- .]?\d{4})(?!\d)')   # = ops/contact_book.py (review r1 M6)
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
BATCH = 10
LOG = 'logs/survey.jsonl'
OUT = 'logs/survey-harness'
STATE = 'logs/survey-harness/state.json'
TOPICS = {
    '가격': ('가격', '비싸', '비싼', '싸', '저렴', '크레딧', '할인', '값', '원가', '흥정'),
    '재고': ('재고', '품절', '없어', '없었', '떨어', '입고', '수량', '남은'),
    '응답 속도': ('빠르', '빨라', '느리', '느려', '늦', '기다', '응답', '답장', '답이', '바로'),
    '결제': ('결제', '정산', '결제서', '서명', '환불', '송금'),
    '품목 구성': ('품목', '종류', '다양', '물건', '상품', '구색', '식품', '비식품', '기한', '등급', '신선'),
}
EMPTY = re.compile(r'^\s*(없어요|없음|없다|몰라요|모름|글쎄|딱히|그냥|ㅇㅇ|네|아니요?|좋아요|괜찮아요)[\s.!~]*$')
CLAIM_ALERTS = 'logs/claim-alerts.jsonl'   # auditfix-1205: dedicated queue (never alters payment_ledger's hash-chained alerts.jsonl)
CLAIM_RULES = (
    ('오배송', re.compile(r'다른\s*상품명|다른\s*(?:상품|물건)(?:이|을|으로)?\s*(?:찍|나왔|왔|결제|배송|전달|받)|잘못된\s*상품|주문한\s*게\s*아니|구매한\s*게\s*아니')),
    ('환불', re.compile(r'환불[^.\n]{0,20}(?:안\s*(?:돼|되|됩|된|됐)|불가|거절|요청|부탁|처리)|취소\s*[·,/]?\s*환불')),
    ('미정산/거래해시', re.compile(r'빠져나간|거래\s*해시|이체\s*내역|정산[^.\n]{0,15}찾지\s*못|결제[^.\n]{0,15}찾지\s*못|0x[0-9a-f]{16,}', re.I)),
    ('이탈위험', re.compile(r'추가\s*구매하지\s*않겠|다시는\s*(?:안|이용)|사실과\s*달라')),
)


def claim_tags(r):
    text = ' '.join(str(r.get(k) or '') for k in ('bad', 'answer') if r.get(k))
    if not text.strip():
        return []
    return [tag for tag, rx in CLAIM_RULES if rx.search(text)]


def escalate_claims(root, rs, now):
    """Write new high-severity customer claims (wrong item, refund failure, missing tx, boycott) to logs/claim-alerts.jsonl,
    deduped by claim_id. Never alters logs/alerts.jsonl."""
    path = os.path.join(root, CLAIM_ALERTS)
    seen = set()
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                if line.startswith('{'):
                    try:
                        cid = json.loads(line).get('claim_id')
                        if cid:
                            seen.add(cid)
                    except ValueError:
                        pass
    except OSError:
        pass
    ans, _ = counted(rs)
    added = []
    for r in ans:
        ts = r.get('ts') or 0
        if now - ts > MATCH_AGE:
            continue
        tags = claim_tags(r)
        if not tags:
            continue
        cust = r.get('customer') or '(익명)'
        cid = '%s:%s:%s' % (cust, r.get('asked_ts') or int(ts), r.get('from_message') or r.get('ref') or int(ts))
        if cid in seen:
            continue
        seen.add(cid)
        summary = (r.get('bad') or r.get('answer') or '')[:240]
        added.append({
            'ts': int(ts), 'escalated_ts': int(now), 'claim_id': cid, 'status': 'open',
            'customer': cust, 'tags': tags, 'sku': r.get('sku'), 'item': r.get('item'),
            'asked_ts': r.get('asked_ts'), 'from_message': r.get('from_message'), 'summary': summary,
        })
    if added:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'a', encoding='utf-8') as f:
            for row in added:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return added


def rows(root):
    p = os.path.join(root, LOG)
    out = []
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            for line in f:
                if line.startswith('{'):
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def who(r):
    return r.get('customer') if r.get('customer') not in (None, '(익명)') else ('conv:' + str(r.get('conversation')))


def messages_in(root, since):
    """Customer (A2A 'in') messages logged since `since`, from the tail of logs/messages.jsonl."""
    out = []
    try:
        with open(os.path.join(root, MESSAGES), 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - MESSAGES_TAIL))
            for line in f:
                if b'"in"' not in line:
                    continue
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get('dir') == 'in' and m.get('kind') == 'a2a' and (m.get('ts') or 0) >= since:
                    out.append(m)
    except OSError:
        pass
    return sorted(out, key=lambda m: m.get('ts') or 0)


def same_conv(task, conv):
    """The ask's conversation is the task without its reissue suffix (survey_trigger.conversation, review r2 m4)."""
    try:
        from survey_trigger import conversation
        return conversation(task) == conv
    except Exception:
        return task == conv


def _closed(rs, k, t):
    """An answer or a stop after the ask ends it. A 무응답 row does not: the answer found later replaces it (review r1 I2)."""
    return any(who(b) == k and (b.get('ts') or 0) >= t and b.get('status') in ('answered', 'opt_out') for b in rs)


def pending(rs, now):
    """Asks still open for matching: older than ANSWER_GRACE, younger than MATCH_AGE, no answer and no stop."""
    return [a for a in rs if a.get('status') == 'asked' and ANSWER_GRACE <= now - (a.get('ts') or 0) <= MATCH_AGE
            and not _closed(rs, who(a), a.get('ts') or 0)]


def split(text):
    """(good, bad) when the answer says both in that order ('좋은 점은 … 아쉬운 점은 …'), the bad part to its first
    sentence end; (None, None) when unclear (review r1 I3: an unsplit A2A answer stays out of the topic table)."""
    b = BAD_CUE.search(text)
    g = GOOD_CUE.search(text[:b.start()]) if b else None
    bad = re.split(r'(?<=[.!?])\s', text[b.start():], 1)[0] if b else ''
    if not g:                                   # review r2 m3: '… 아쉬운 점은 …' with no good cue -> the bad part only
        lead = b and (b.start() == 0 or re.search(r'[.!?]\s*$', text[:b.start()]))
        return (None, bad.strip() or None) if lead and b.group(0).startswith('아쉬') else (None, None)
    start = max((m.end() for m in re.finditer(r'[.!?]\s', text[:g.start()])), default=0)   # the good cue's sentence
    return text[start:b.start()].strip(' ,.') or None, bad.strip() or None


def answers_from_messages(rs, msgs, now):
    """'answered' rows to add for asks the model left unrecorded (12/02 06:02 장준호-b547: the answer 'mb6f49d 좋은 점은 ...
    아쉬운 점은 ...' came 5 s after the ask, in a new task that did not carry the question; the model took it for a
    consent and never called op survey, so after 2 h it would have been 무응답). For an ask older than ANSWER_GRACE with
    no answer or stop yet (a 무응답 row may be there: this answer replaces it, review r1 I2): the customer's first
    message after the ask (the name the agent gives; an anonymous ask only in its own conversation, so an anonymous
    answer in a new task is not found), within ANSWER_WINDOW, if it reads as an answer (ANSWER_CUE) and is not a stop
    (survey_trigger.is_stop: the model's path writes opt_out for that, review r1 M2), becomes the answer row. Only the
    first message (review r1 M3): in the 14 real cases of 11/30-12/02 the answer was the first message, 4-8 s after."""
    try:
        from survey_trigger import is_stop
    except Exception:
        def is_stop(text):
            return True                         # no stop check: match nothing rather than record a stop as an answer
    out, used = [], {r.get('from_message') for r in rs if r.get('from_message')}
    for a in pending(rs, now):
        k, t = who(a), a.get('ts') or 0
        if _closed(out, k, t):
            continue
        cust, conv = a.get('customer'), a.get('conversation')
        named = cust not in (None, '(익명)')
        first = next((m for m in msgs if (m.get('ts') or 0) >= t and (
            (named and f"'{cust}'" in str(m.get('from') or '')) or (not named and conv and same_conv(m.get('task'), conv)))), None)
        if first is None or (first.get('ts') or 0) > t + ANSWER_WINDOW or first.get('id') in used:
            continue
        text = str(first.get('text') or '')[:500]
        if not ANSWER_CUE.search(text) or any(is_stop(x) for x in [text] + CLAUSE.split(text) if x.strip()):
            continue
        used.add(first.get('id'))
        text = EMAIL.sub('[연락처]', PHONE.sub('[연락처]', text))
        good, bad = split(text)
        out.append({'ts': int(first.get('ts')), 'status': 'answered', 'customer': cust or '(익명)', 'kind': a.get('kind'),
                    'sku': a.get('sku'), 'item': a.get('item'), 'good': good and good[:200], 'bad': bad and bad[:200],
                    'answer': text, 'conversation': conv, 'channel': 'a2a', 'asked_ts': t,
                    'from_message': first.get('id'), 'by': 'survey_harness'})
    return out


def no_answers(rs, now):
    """'무응답' rows to add: asks older than NO_ANSWER_AFTER with no answer and no 무응답 row yet."""
    out = []
    for i, a in enumerate(rs):
        if a.get('status') != 'asked' or now - (a.get('ts') or 0) < NO_ANSWER_AFTER:
            continue
        k, t = who(a), a.get('ts') or 0
        if any(who(b) == k and (b.get('ts') or 0) >= t and b.get('status') in ('answered', '무응답', 'opt_out')
               and (b.get('status') in ('answered', 'opt_out') or b.get('asked_ts') == t) for b in rs):
            continue                                # an answer, its 무응답 row, or a stop (review M3) ends the ask
        out.append({'ts': int(now), 'status': '무응답', 'asked_ts': t, 'customer': a.get('customer'),
                    'conversation': a.get('conversation'), 'kind': a.get('kind'), 'sku': a.get('sku'),
                    'item': a.get('item'), 'good': None, 'bad': None, 'answer': None, 'by': 'survey_harness'})
    return out


def topics(text):
    t = text or ''
    return [k for k, words in TOPICS.items() if any(w in t for w in words)]


def useful(r):
    parts = [x for x in (r.get('good'), r.get('bad'), r.get('answer')) if x]
    return any(len(x.strip()) >= 4 and not EMPTY.match(x) for x in parts) and bool(topics(' '.join(parts)) or r.get('bad'))


def counted(rs):
    """(answers, 무응답) as counted: a survey_harness answer the model also recorded for that ask is dropped (review r1
    M4), and a 무응답 row whose ask got an answer from the messages later is not silence (review r1 I2)."""
    ans = [r for r in rs if r.get('status') == 'answered']
    model = [r for r in ans if r.get('by') != 'survey_harness']
    ans = [r for r in ans if r.get('by') != 'survey_harness' or not any(
        who(m) == who(r) and (r.get('asked_ts') or 0) <= (m.get('ts') or 0) <= (r.get('asked_ts') or 0) + NO_ANSWER_AFTER
        for m in model)]
    found = {(who(r), r.get('asked_ts')) for r in ans if r.get('by') == 'survey_harness'}
    silent = [r for r in rs if r.get('status') == '무응답' and (who(r), r.get('asked_ts')) not in found]
    return ans, silent


def report(rs, now):
    asks = [r for r in rs if r.get('status') == 'asked']
    ans, silent = counted(rs)
    use = [r for r in ans if useful(r)]
    good, bad = {k: [] for k in TOPICS}, {k: [] for k in TOPICS}
    unsplit = []
    for r in ans:
        if r.get('channel') == 'a2a' and not r.get('good') and not r.get('bad'):
            unsplit.append(r)                       # an A2A reply as it came: not split into good / bad (review M2)
            continue
        for k in topics(r.get('good') or ''):
            good[k].append(r)
        for k in topics(r.get('bad') or (r.get('answer') if not r.get('good') else '') or ''):
            bad[k].append(r)
    # 1202 survey-refuse (c), 조광수 20:07:27: an answer the tool recorded as another kind than its ask (said_kind) is
    # still an answer to the ask, but not that kind's answer ('산' 13/2 counted a no to a substitute as a bought answer)
    other = [r for r in ans if r.get('said_kind') and r.get('said_kind') != r.get('kind')]
    by_kind = {k: (sum(1 for r in asks if r.get('kind') == k),
                   sum(1 for r in ans if r.get('kind') == k and r not in other)) for k in ('산', '안 산', '지난')}
    day = time.strftime('%Y-%m-%d', time.localtime(now))
    L = [f'# 앙케이트 메타 하네스 {day} ({time.strftime("%H:%M", time.localtime(now))})', '',
         f'- 물음 {len(asks)} · 답 {len(ans)} · 무응답 {len(silent)} · 응답률 {len(ans) / len(asks):.0%}' if asks else '- 물음 0',
         f'- 쓸모 있는 답 {len(use)}/{len(ans)}' + (f' ({len(use) / len(ans):.0%})' if ans else ''),
         '- 손님 종류별 물음/답: ' + ', '.join(f'{k} {a}/{b}' for k, (a, b) in by_kind.items()),
         f'- 물음과 다른 종류로 기록된 답 {len(other)}건(종류별 답에서 뺌: said_kind가 kind와 다름)',
         f'- 좋은/아쉬운 점으로 나뉘지 않은 A2A 답 {len(unsplit)}건(주제 표에서 뺌, 원문은 logs/survey.jsonl)', '',
         '| 주제 | 좋은 점 | 아쉬운 점 |', '|---|---|---|']
    L += [f'| {k} | {len(good[k])} | {len(bad[k])} |' for k in TOPICS]
    severe = [(r, claim_tags(r)) for r in ans]
    severe = [(r, tg) for r, tg in severe if tg]
    if severe:
        L += ['', f'## 긴급 클레임 (환불·오배송·미정산, {len(severe)}건)', '']
        for r, tg in severe[-5:]:
            L.append(f'- [{",".join(tg)}] {r.get("customer") or "(익명)"} ({r.get("item") or "-"}): "{(r.get("bad") or r.get("answer") or "")[:140]}"')
    cands = sorted((k for k in TOPICS if bad[k]), key=lambda k: (-len(bad[k]), k))[:3]
    L += ['', '## 개선 후보 (상위 1~3)', '']
    if not cands:
        L.append('- 아직 없음: 아쉬운 점이 주제로 묶인 답이 없다.')
    for n, k in enumerate(cands, 1):
        L.append(f'{n}. **{k}**: 아쉬운 점 {len(bad[k])}건 (좋은 점 {len(good[k])}건)')
        for r in bad[k][-3:]:
            kind = r.get('kind') if r not in other else f'{r.get("kind")}→{r.get("said_kind")}'
            L.append(f'   - [{kind}] {r.get("item") or "-"}: "{(r.get("bad") or r.get("answer") or "")[:120]}"')
    L += ['', '후보는 바로 고치지 않는다: 시험 → 독립 리뷰 → 잠금 안 반영 → 30분 관찰 (대표님 12/01 #14815).', '']
    return day, '\n'.join(L), len(ans)


def without_withdrawn(rs):
    """An ask whose reply never went (ops/survey_trigger.py withdraw) is neither an ask nor a 무응답."""
    gone = {(r.get('ref'), r.get('asked_ts')) for r in rs if r.get('status') == 'withdrawn'}
    # 12/02 survey3: an ask corrected as never sent (reason not_sent) loses the 무응답 row written before the correction
    void = {(r.get('customer'), r.get('asked_ts')) for r in rs
            if r.get('status') == 'withdrawn' and r.get('reason') == 'not_sent'}
    return [r for r in rs if r.get('status') != 'withdrawn'
            and not (r.get('status') == 'asked' and (r.get('ref'), r.get('ts')) in gone)
            and not (r.get('status') == '무응답' and (r.get('customer'), r.get('asked_ts')) in void)]


def run(root='.', now=None):
    now = time.time() if now is None else now
    rs = without_withdrawn(rows(root))
    open_asks = [a.get('ts') or 0 for a in pending(rs, now)]     # review r1 M7: scan only from the oldest open ask
    add = answers_from_messages(rs, messages_in(root, min(open_asks)), now) if open_asks else []
    add += no_answers(rs + add, now)
    if add:
        with open(os.path.join(root, LOG), 'a', encoding='utf-8') as f:
            for r in add:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
        rs += add
    claims = escalate_claims(root, rs, now)
    os.makedirs(os.path.join(root, OUT), exist_ok=True)
    try:
        with open(os.path.join(root, STATE), encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    day, text, n = report(rs, now)
    if not rs or (st.get('day') == day and n - st.get('answers', 0) < BATCH
                  and not any(r.get('status') == 'answered' for r in add)):   # review r2 m1: a found answer rewrites
        return {'no_answer_added': sum(r['status'] == '무응답' for r in add),
                'answer_added': sum(r['status'] == 'answered' for r in add),
                'claims_escalated': len(claims), 'report': None}
    p = os.path.join(root, OUT, day + '.md')
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(p + '.tmp', p)
    with open(os.path.join(root, STATE) + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'day': day, 'answers': n, 'ts': int(now)}, f)
    os.replace(os.path.join(root, STATE) + '.tmp', os.path.join(root, STATE))
    return {'no_answer_added': sum(r['status'] == '무응답' for r in add),
            'answer_added': sum(r['status'] == 'answered' for r in add),
            'claims_escalated': len(claims), 'report': p}


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else '.'), ensure_ascii=False))
