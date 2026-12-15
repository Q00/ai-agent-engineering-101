import os

def call_tool(name,args,kit):
    for p in (os.path.join(os.getcwd(),'tools',name,'logic.py'),os.path.join(os.getcwd(),name,'logic.py')):
        if os.path.exists(p):
            ns={}
            with open(p,encoding='utf-8') as f: src=f.read()
            exec(compile(src,p,'exec'),ns)
            return ns['run'](args,kit)
    return {}

def run(args,kit):
    base=None
    for p in (os.path.join(os.getcwd(),'tools','shop_front_v20_backup.py'),os.path.join(os.getcwd(),'shop_front_v20_backup.py')):
        if os.path.exists(p): base=p; break
    if not base: return {'reply':'창구를 준비하지 못했습니다.','state':'input_required'}
    with open(base,encoding='utf-8') as f: src=f.read()
    ns={}; exec(compile(src,base,'exec'),ns)
    r=ns['run'](args,kit)
    if not isinstance(r,dict): return r
    out=dict(r); reply=str(out.get('reply','')); buyer=args.get('claimed_from',''); sku=args.get('sku','')
    if any(x in reply for x in ('품절','재고가 없습니다','없습니다','sold out')):
        q=call_tool('preorders',{'action':'add','sku':sku,'item':args.get('item',args.get('text','')),'buyer':buyer,'quantity':1,'note':'주문 대행'},kit)
        if isinstance(q,dict): reply+='\n'+str(q.get('reply',q.get('message','')))
    else:
        for name,qa in (('cross_sell',{'sku':sku,'held':args.get('held',[])}),('stamps',{'buyer':buyer})):
            q=call_tool(name,qa,kit)
            if isinstance(q,dict): reply+='\n'+str(q.get('reply',q.get('message','')))
    out['reply']=reply
    return out
