"""live (감사): records: one line per enquiry (data/visits.jsonl) and the mini app's live numbers (app/live.json).
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_live = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



def visit(rec):
    if TESTING[0]: return
    try:
        with open('data/visits.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass


def write_live(lines, now):
    """The mini app's live numbers (app/live.json), rewritten on every call of this tool: no timer needed."""
    try:
        try: st = json.load(open('data/settle_state.json', encoding='utf-8'))
        except Exception: st = {}
        vs = []
        try:
            for l in open('data/visits.jsonl', encoding='utf-8'):
                v = json.loads(l)
                f = str(v.get('from'))
                if f not in ('test', '운영자-점검', '서명-점검', 'None') and not f.startswith('guest-') and f != '사장님': vs.append(v)
        except Exception: pass
        who = {}
        for v in vs:
            k = v.get('clerk') or ('규칙' if v.get('step') == 'rule' else '기타')
            w = who.setdefault(k, {'visits': 0, 'quoted': 0})
            w['visits'] += 1; w['quoted'] += v.get('result') == 'quoted'
        asks = {}
        try:
            for l in open('data/asks.jsonl', encoding='utf-8'):
                a = json.loads(l)
                if a.get('from') in ('운영자-점검', 'test'): continue
                for m in a.get('missing') or []: asks[m] = asks.get(m, 0) + 1
        except Exception: pass
        hm = lambda t: time.strftime('%H:%M', time.gmtime(float(t or 0) + 9 * 3600))
        live = {'as_of': hm(now), 'sales_count': st.get('count', 0), 'revenue': st.get('revenue', 0),
                'customers': len(st.get('buyers') or {}), 'repeat_customers': sum(1 for n in (st.get('buyers') or {}).values() if n > 1),
                'last_sales': [{'at': hm(x.get('ts')), 'buyer': x.get('buyer'), 'name': x.get('name'), 'grade': x.get('grade'),
                                'amount': x.get('amount')} for x in (st.get('sales') or [])[-12:]][::-1],
                'stock': [{'name': ln['name'], 'grade': ln['grade'], 'hours': ln['units'][0]['hours'], 'price': ln['units'][0]['price'],
                           'count': len(ln['units']), 'clear': bool(ln['units'][0].get('clear'))} for ln in lines],
                'visits': {'total': len(vs), 'h1': sum(1 for v in vs if v['ts'] > now - 3600),
                           'quoted': sum(1 for v in vs if v.get('result') == 'quoted'),
                           'missing': sum(1 for v in vs if v.get('result') == 'missing')},
                'managers': who, 'asks': sorted(asks.items(), key=lambda kv: -kv[1])[:10],
                'recent': [{'at': hm(v['ts']), 'from': v.get('from'), 'text': str(v.get('text') or '')[:140], 'result': v.get('result'),
                            'by': v.get('clerk') or v.get('step'), 'picks': [p[0] for p in v.get('picks') or []]} for v in vs[-12:]][::-1]}
        with open('app/live.json', 'w', encoding='utf-8') as f: f.write(json.dumps(live, ensure_ascii=False))
    except Exception:
        pass


def run(args, kit):
    return {'ok': True, 'tool': 'live', 'has': ['visit', 'write_live']}
