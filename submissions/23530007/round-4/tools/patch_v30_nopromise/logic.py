import os
P='state/shop_a2a_v30.py'
A="'아쉽게도 %s는 지금 없어요. 약 20분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.'"
B="'죄송해요, %s는 지금 저희 가게에 없어요.'"
def run(args, kit):
    s=open(P,encoding='utf-8').read()
    n=s.replace(A,B)
    compile(n,'v30','exec')
    ap=bool(args.get('apply') and not kit.testing)
    if ap:
        open('state/shop_a2a_v30_bak_449.py','w',encoding='utf-8').write(s)
        open(P+'.tmp','w',encoding='utf-8').write(n)
        os.replace(P+'.tmp',P)
    return {'changed':n!=s,'applied':ap}