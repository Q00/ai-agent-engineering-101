"""leads (리뷰·CS): customers who wrote that they could not find something we have: one forum line each, never more people than units.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_leads = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('match', 'carenotes')
def leads_op(args, kit, lines, now):
    """shopagent {"op": "leads"}: a line for each such customer, and a care note of what we told them."""
    if True:                        # customers who wrote that they could not find something we have
        try: leads = json.load(open('data/leads.json', encoding='utf-8')).get('leads', [])
        except Exception: leads = []
        try: done = set(json.load(open('data/leads_done.json', encoding='utf-8')))
        except Exception: done = set()
        out, given = [], {}
        # 11-29 (diagnosis 29): one unit of 취나물 was promised to three customers in 22 minutes, each in a reply of its own.
        # A line is offered to as many customers as it has units, less the replies of the last hour that named it.
        told = []
        try:
            for row in open('data/book.jsonl', encoding='utf-8'):
                if '"forum_post"' in row:
                    z = json.loads(row)
                    if float(z.get('ts') or 0) > now - 3600 and '찾으시던' in str(z.get('text')): told.append(str(z.get('text')))
        except Exception: pass
        said = lambda x: sum(1 for t in told if x['name'][:34] in t and f"{x['grade']}등급" in t)
        for l in sorted(leads, key=lambda l: -l.get('ts', 0)):
            key = f'{l.get("id")}:{l.get("family")}'
            if key in done or l.get('ts', 0) < now - 45 * 60 or len(out) >= 4: continue
            hits = match_lines(str(l.get('family')), [ln for ln in lines if ln['grade'] in ('A', 'B') and not ln['units'][0].get('clear')])
            # never promise the same unit to two people: a line is offered to as many customers as it has units
            cand = [x for v in hits.values() for _, x in v if given.get(x['id'], 0) + said(x) < len(x['units'])]
            if not cand: continue
            gapless = [x for x in cand if not spec_gap(l.get('said'), x['name'])]
            ln = sorted(gapless or cand, key=lambda x: (x['grade'], -(x['units'][0]['hours'] or 0)))[0]
            u, gap = ln['units'][0], spec_gap(l.get('said'), ln['name'])
            given[ln['id']] = given.get(ln['id'], 0) + 1
            nm = str(l.get('who')).split('-')[0]
            line = f'{nm}님, 찾으시던 {l.get("family")} 아마-ZONE에 있습니다: {ln["name"][:34]} {ln["grade"]}등급 {u["price"]:,}크레딧 · 남은 기한 {u["hours"]}시간 · 재고 {len(ln["units"])}개 · buy에 아마-ZONE'
            if gap: line += f' (찾으시던 {gap.split(" / ")[0]} 규격은 없고 이 규격입니다)'
            out.append({'thread': l.get('id'), 'who': l.get('who'), 'wanted': l.get('family'), 'customer_said': l.get('said'), 'line': line})
            care_add(l.get('who'), {'ts': now, 'kind': 'lead', 'wanted': l.get('family'), 'item': ln['name'][:40], 'sku': ln['sku'],
                                    'grade': ln['grade'], 'price': u['price'], 'spec_gap': gap, 'thread': l.get('id')})
            done.add(key)
        if out and not TESTING[0]:
            with open('data/leads_done.json', 'w', encoding='utf-8') as f: f.write(json.dumps(sorted(done)[-400:]))
        return {'leads': out, 'as_of': now, 'reply_in_thread': out[0]['thread'] if out else None,
                'how': "lead 하나에 forumpost 하나(5분에 한 번): thread에 그 lead의 thread 값을 넣고 text는 그 lead의 line 그대로. 손님은 글의 앞 240자만 본다. 남은 lead는 다음에 깰 때 올린다."}


def run(args, kit):
    return {'ok': True, 'tool': 'leads', 'has': ['leads_op']}
