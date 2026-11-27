import os, time, json
P='state/a2a_price_base.py'
OLD1="                m = _g(P, ['price', 'long_life', 'short'], 0.60)\n                last = d < 1\n"
NEW1=OLD1+"            if grade == 'C':\n                m = min(m, _g(P, ['price', 'long_life', 'C'], 0.50))\n"
OLD2="{'A': 0.84, 'B': 0.72}.get(grade, 0.60))\n    else:\n        fresh"
NEW2="{'A': 0.84, 'B': 0.72}.get(grade, 0.50))\n    else:\n        fresh"

def check(src):
    ns={'__name__':'pp'}
    exec(src, ns)
    now=time.time()
    pars={'price':{'long_life':{'d14':0.84,'d5':0.72,'short':0.6,'C':0.5},'goods':{'A':0.84,'B':0.72,'C':0.5}}}
    def u(g,kind,h,cost=1000):
        return {'sku':'GTEST0001','list_price':10000,'cost':cost,'grade':g,'kind':kind,'expires_at':(now+h*3600) if h else None,'supplied_at':now-3600}
    out={}
    for k,un,sh in [('llC',u('C','food',720),{'GTEST0001':720}),('llA',u('A','food',720),{'GTEST0001':720}),('gC',u('C','goods',None),{})]:
        if un['expires_at'] is None: un.pop('expires_at')
        q=ns['pr_quote'](un, sh, 0, pars, now)
        out[k]=q.get('price')
    return out

def run(args, kit):
    src=open(P,encoding='utf-8').read()
    if "['price', 'long_life', 'C']" in src:
        return {'ok':True,'already':True,'check':check(src)}
    if OLD1 not in src:
        return {'ok':False,'err':'anchor1 missing'}
    new=src.replace(OLD1,NEW1,1)
    if OLD2 in new:
        new=new.replace(OLD2,NEW2,1)
    before=check(src); after=check(new)
    ok=after['llC']<=5100 and after['llA']==before['llA']
    res={'ok':ok,'before':before,'after':after,'goods_default':OLD2 in src}
    if ok and args.get('apply') and not kit.testing:
        open('state/a2a_price_base_bak372.py','w',encoding='utf-8').write(src)
        tmp=P+'.tmp'
        open(tmp,'w',encoding='utf-8').write(new)
        os.replace(tmp,P)
        res['applied']=True
    return res
