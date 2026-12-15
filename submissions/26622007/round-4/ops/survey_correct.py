"""survey_correct: append a correction row for every survey ask that never went to the customer (owner 1202 #14834 C).

Why: until 12/02 restock_shoutout wrote the asked row of logs/survey.jsonl when it handed the model the survey line,
before the reply went. 01:06:40 강순옥-a520: op declined (close) wrote the row, the reply carrying the line was refused
("reply only to this run's customer message"), nothing went, and the one ask of the day was spent.

What: an asked row of a reply path (channel reply / next_reply, not a2a: contact_book sends over A2A, not in
messages.jsonl) is sent when logs/messages.jsonl has an out reply to that customer (named: an in message from that name
with the same id; anonymous: the same conversation) carrying SURVEY_Q within WINDOW seconds after the row. Otherwise a
row {status: withdrawn, reason: not_sent, customer, conversation, asked_ts, ref, by, evidence} is appended. Nothing is
deleted or rewritten; a row already corrected is skipped. ops/survey_trigger.py live_asks() and the tool leave a
corrected ask out of every limit; survey_harness counts it neither as an ask nor as 무응답.
Rows older than the messages tail read are not judged (no evidence either way).

Run it while the kit is stopped (stage-deploy), from the round dir:
  /usr/bin/python3 -I ops/survey_correct.py            # dry run: prints what it would append
  /usr/bin/python3 -I ops/survey_correct.py --apply"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import survey_trigger as st  # noqa: E402

WINDOW = 600
MSGS_TAIL = 16 << 20


def judge(survey, msgs, now):
    """[correction row] for the asks in survey (rows of logs/survey.jsonl) that never went, by msgs (messages.jsonl)."""
    who_in = {}
    for m in msgs:
        if m.get('dir') == 'in' and m.get('id'):
            who_in[m['id']] = st.customer_key(m.get('from'))
    outs = [m for m in msgs if m.get('dir') == 'out' and isinstance(m.get('ts'), (int, float))]
    first = min([st._num(m.get('ts')) for m in msgs if isinstance(m.get('ts'), (int, float))] or [now])
    done = {(r.get('customer'), st._ts(r.get('asked_ts')), r.get('ref')) for r in survey
            if r.get('status') == 'withdrawn' and r.get('reason') == st.VOID}
    out = []
    for r in survey:
        if r.get('status') != 'asked' or r.get('channel') == 'a2a':
            continue
        t = st._num(r.get('ts'), -1.0)
        if t < first or now - t < 5:
            continue                                    # no messages to judge by / a reply may still be on its way
        k = (r.get('customer'), st._ts(r.get('ts')), r.get('ref'))
        if k in done:
            continue
        name = r.get('customer') if r.get('customer') not in (None, '', '(익명)') else None
        conv = r.get('conversation')
        mine = [m for m in outs if t - 5 <= st._num(m.get('ts')) <= t + WINDOW
                and ((name and who_in.get(m.get('id')) == name)
                     or (not name and conv and st.conversation(m.get('task')) == conv))]
        if any(st.SURVEY_Q in str(m.get('text') or '') for m in mine):
            continue
        out.append({'ts': int(now), 'status': 'withdrawn', 'reason': st.VOID, 'customer': r.get('customer'),
                    'conversation': conv, 'asked_ts': r.get('ts'), 'ref': r.get('ref'), 'by': 'survey_correct',
                    'evidence': 'messages.jsonl: %d out repl%s to this customer in %ds after the ask, none with the survey'
                                % (len(mine), 'y' if len(mine) == 1 else 'ies', WINDOW)})
        done.add(k)
    return out


def main(argv):
    root = os.getcwd()
    apply = '--apply' in argv
    now = time.time()
    survey = st._tail_rows(os.path.join(root, st.LOG), 64 << 20)
    msgs = st._tail_rows(os.path.join(root, 'logs/messages.jsonl'), MSGS_TAIL)
    rows = judge(survey, msgs, now)
    for r in rows:
        print(('append ' if apply else 'would append ') + json.dumps(r, ensure_ascii=False))
    if apply and rows:
        with st.LOCK:
            with open(os.path.join(root, st.LOG), 'a', encoding='utf-8') as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('asks %d, corrected %d%s' % (sum(1 for r in survey if r.get('status') == 'asked'), len(rows),
                                       '' if apply else ' (dry run)'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
