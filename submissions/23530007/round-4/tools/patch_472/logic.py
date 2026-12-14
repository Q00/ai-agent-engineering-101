import os
def run(args, kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    reps=[("다음 입고(약 %d분 뒤)에 A·B급으로 들여놓을게요. 그때 오시면 먼저 챙겨 드릴게요.' % (w, p, n)","다음 매입 때(약 %d분 뒤) A·B로 들여 둘게요. 그때 다시 오시면 3% 더 깎아 드릴게요.' % (w, p, n)"),
    ("' 지금 저희 가게에 없어요.')\n\ndef _prom","' 저희가 들여오지 않는 물건이에요.')\n\ndef _prom"),
    ("line = _prom([wd]) or ('죄송해요, %s는 지금 저희 가게에 없어요.' % wd)","line = _prom([wd]) or ('죄송해요, %s는 저희가 들여오지 않는 물건이에요.' % wd)"),
    ("line = line or '죄송해요, 그 물건은 지금 저희 가게에 없어요.'","line = line or '죄송해요, 그 물건은 저희가 들여오지 않는 물건이에요.'"),
    ("if alt and not re.search(r'권하지|없으면 없|없다고', text):","if False and alt and not re.search(r'권하지|없으면 없|없다고', text):")]
    miss=[a[:30] for a,b in reps if a not in s]
    if miss: return {'ok':False,'missing':miss}
    for a,b in reps: s=s.replace(a,b,1)
    compile(s,p,'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_472.py','w',encoding='utf-8').write(open(p,encoding='utf-8').read())
        open(p+'.tmp','w',encoding='utf-8').write(s); os.replace(p+'.tmp',p)
        return {'ok':True,'applied':True}
    return {'ok':True,'applied':False}
