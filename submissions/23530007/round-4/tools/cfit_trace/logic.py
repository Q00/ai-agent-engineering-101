import json, time, traceback

class K:
    def __init__(s, k):
        s._k = k
        s.testing = True
    def __getattr__(s, a):
        return getattr(s._k, a)


def run(args, kit):
    t = args.get('text') or '둥굴레차 있어요?'; who = args.get('who') or 'C줄점검'
    k = K(kit); out = {}
    try:
        G = {}
        exec(compile(open('state/a2a_new_v11.py', encoding='utf-8').read(), 'v11', 'exec'), G)
        ns = {}; G['_lib'](ns)
        a = {'text': t, 'data': {}, 'claimed_from': who, 'task_id': 'x', 'context_id': 'c', 'history': []}
        r = G['_FLOW_PRE_CFIT'](a, k, ns)
        out['r_keys'] = list(r.keys()) if isinstance(r, dict) else str(type(r))
        out['data_keys'] = list((r.get('data') or {}).keys()) if isinstance(r.get('data'), dict) else repr(r.get('data'))[:80]
        out['defer'] = r.get('defer')
        out['noc'] = bool(G['NOC'].search(t)); out['clr'] = bool(G['CLR406_CF'].search(t))
        out['same_flow'] = G['_flow'] is not G['_FLOW_PRE_CFIT']
        full = G['_flow'](a, k, ns)
        out['full_tail'] = str(full.get('reply'))[-150:]
        now = time.time()
        inv = ns['st_inventory'](k)
        raw = list(inv.get('units', [])) + list(inv.get('stale_c', []) or [])
        hits = [u for u in raw if str(u.get('grade')).upper() == 'C' and G['_hit'](u, t)]
        out['c_hits'] = len(hits)
        if hits:
            u = hits[0]
            out['t_exp'] = G['_t'](u.get('expires_at'))
            P = json.load(open('ops/params.json', encoding='utf-8'))
            out['price'] = ns['pr_quote'](u, {}, 0, P, now).get('price')
    except Exception:
        out['tb'] = traceback.format_exc()[-1500:]
    return out