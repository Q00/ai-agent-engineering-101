def run(args, kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    if '#472e' in s: return {'ok':True,'note':'already'}
    add="\n\n_FLOW_PRE_472E = _flow  #472e\ndef _flow(a, kit, ns):\n    r = _FLOW_PRE_472E(a, kit, ns)\n    try:\n        rep = str(r.get('reply') or '') if isinstance(r, dict) else ''\n        if rep.startswith('죄송해요') and '같은 종류로 이것이' in rep:\n            h = rep.split('처음 뵙겠습니다')[0].split('찾으시는 건 지금 없지만')[0].strip()\n            return {'reply': h, 'state': 'input_required'}\n    except Exception:\n        pass\n    return r\n"
    if kit.testing or not args.get('apply'): compile(s+add,'x','exec'); return {'ok':True,'dry':True}
    open('state/a2a_new_v11_bak_472e.py','w',encoding='utf-8').write(s)
    compile(s+add,'x','exec')
    open(p,'w',encoding='utf-8').write(s+add)
    return {'ok':True}
