import os
def run(args,kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    old="    r = _f7(a, kit, ns)\n    try:\n        if not isinstance(r, dict) or r.get('defer'): return r\n"
    new="    try:\n        _nm = [w for w in re.findall(r'[가-힣]*나물', text) if len(w) > 2]\n        if _nm and not any(_nm[0] in str(u.get('name')) for u in units):\n            return {'reply': '죄송해요, %s는 지금 저희 가게에 없어요.' % _nm[0], 'state': 'input_required'}\n    except Exception: pass\n"+old
    if s.count(old)!=1: return {'ok':False,'why':'anchor %d'%s.count(old)}
    n=s.replace(old,new); compile(n,p,'exec')
    if kit.testing or not args.get('apply'): return {'ok':True,'dry':True}
    open('state/a2a_new_v11_bak_namul.py','w',encoding='utf-8').write(s)
    open(p+'.tmp','w',encoding='utf-8').write(n); os.replace(p+'.tmp',p)
    return {'ok':True,'applied':True}
