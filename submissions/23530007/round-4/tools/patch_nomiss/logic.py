import re, os
NEW = '''        if rep.startswith('죄송합니다, 찾으시는'):
            if re.search(r'전부|모두|다 살|다 주', text):
                r['reply'] = '앞서 드린 목록이 없어 어느 물건인지 모르겠습니다. 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.'
                r['state'] = 'input_required'; return r
            miss = _miss(units, text, '')
            line = _mline(miss, mins) if miss else ''
            wd = ''
            for w in re.findall(r'[가-힣]{2,}', text):
                if not re.match(r'(있|없|혹시|주세|찾|사고|얼마|가격)', w):
                    wd = re.sub(r'(은|는|이|가|을|를|도|이나|나)$', '', w) if len(w) > 2 else w; break
            if not line and wd:
                line = '아쉽게도 %s는 지금 없어요. 약 %d분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % (wd, mins)
            line = line or '아쉽게도 그 물건은 지금 없어요.'
            kmap = {'망고': '과일', '딸기': '과일', '바나나': '과일', '포도': '과일', '세제': '세제', '샴푸': '세제', '비누': '세제'}
            keys = [v for k, v in kmap.items() if k in text] + ([wd] if wd else [])
            alt = [u for u in units if str(u.get('grade')).upper() in ('A', 'B') and any(k and (k in str(u.get('name')) or k in str(u.get('category'))) for k in keys)]
            r2 = None
            if alt:
                try: r2 = _f7(dict(a, text=alt[0]['sku']), kit, ns)
                except Exception: r2 = None
            if isinstance(r2, dict) and r2.get('data'):
                d = r2['data']
                r2['reply'] = line + '\\n(비슷한 것) %s (SKU %s) %s등급 %s원' % (d.get('name'), d.get('sku'), d.get('grade'), d.get('price'))
                return r2
            r['reply'] = line; r['state'] = 'input_required'; r.pop('data', None)
            return r
'''
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    a = s.index("        if rep.startswith('죄송합니다, 찾으시는'):")
    b = s.index('            return r\n', a) + len('            return r\n')
    out = s[:a] + NEW + s[b:]
    compile(out, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_nomiss.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(out); os.replace(p + '.tmp', p)
        return {'applied': True, 'len': len(out)}
    return {'applied': False, 'compiles': True}
