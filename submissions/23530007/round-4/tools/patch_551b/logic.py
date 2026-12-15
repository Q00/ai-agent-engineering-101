FN = '''

def _list551(a, kit, ns, sel, now):
    try:
        import uuid
        who = str(a.get('claimed_from') or '')
        P = ns['st_params']()
        shelf = a['_shelf'] if '_shelf' in a else ns['st_shelf'](kit)
        lines = []; lst = []; first = None
        for u in sel:
            q = ns['pr_quote'](u, shelf, 0, P, now)
            p = int(q.get('price') or 0)
            if p <= 0:
                continue
            e = _t(u.get('expires_at'))
            if e:
                hh = int((e - now) / 3600)
                left = '기한 ' + (('%d일' % (hh // 24)) if hh >= 48 else ('%d시간' % max(hh, 0)))
            else:
                left = '보증 없음'
            lines.append('%d) %s · C등급 · %s · %s원' % (len(lines) + 1, str(u.get('name'))[:24], left, format(p, ',')))
            lst.append({'unit': u['unit'], 'sku': u['sku'], 'price': p})
            if first is None:
                first = (u, q, p)
        if not first:
            return None
        u, q, p = first
        pay = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'item': u['sku'], 'price': p, 'task': uuid.uuid4().hex[:12], 'iat': int(now), 'unit': u['unit'], 'claim': 'C', 'warranty_hours': 0, 'private': True}
        jwt = kit.sign_jwt(pay, 'shop')
        if '_sess' not in a:
            try:
                ns['st_hold'](kit, ns['st_holds'](now), u['unit'], who, float(P.get('hold_seconds') or 240), now)
                s = ns['st_sess'](who); s.setdefault('disc', {})
                s.update({'last': dict(lst[0]), 'list': lst})
                ns['st_sess_put'](kit, who, s)
            except Exception:
                pass
        rep = 'C등급 처분 상품입니다(보증 없음).\\n' + '\\n'.join(lines) + '\\n1번은 결제서를 드렸어요. buy에 가게 이름 yms979만 적으시면 결제됩니다. 다른 번호를 말씀하시면 그것으로 드려요.'
        return {'reply': rep, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u.get('name'), 'grade': 'C', 'price': p, 'list_price': u.get('list_price')}, 'state': 'completed'}
    except Exception:
        return None
'''
OLD = "rc = _FLOW_PRE_551(dict(a, _units=sel, text='C등급 목록 알려 주세요'), kit, ns)"
NEW = "rc = _list551(a, kit, ns, sel, now)"

def run(args, kit):
    f = 'state/a2a_new_v11.py'
    s = open(f, encoding='utf-8').read()
    if OLD not in s:
        return {'error': 'old line not found', 'has_new': NEW in s}
    s2 = s.replace(OLD, NEW) + FN
    compile(s2, f, 'exec')
    if args.get('apply') and not kit.testing:
        import os
        open('state/a2a_new_v11_bak_551b.py', 'w', encoding='utf-8').write(s)
        open(f + '.tmp', 'w', encoding='utf-8').write(s2)
        os.replace(f + '.tmp', f)
        return {'applied': True}
    return {'applied': False, 'compiles': True}
