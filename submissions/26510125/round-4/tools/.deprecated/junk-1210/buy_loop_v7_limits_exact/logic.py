def run(args, kit):
    path='buy_loop/logic.py'
    with open(path,'r',encoding='utf-8') as f:
        src=f.read()
    lines=src.splitlines(keepends=True)
    if len(lines)!=50:
        return {'ok':False,'reason':'line_count','lines':len(lines)}
    old1='            spent=0'
    new1='            spent=0;spent24=0'
    old2="if time.time()-float(z.get('ts',0))<=3600:spent+=int(z.get('total',0))"
    new2=old2+'\n            if time.time()-float(z.get(\'ts\',0))<=86400:spent24+=int(z.get(\'total\',0))'
    old3='if spent+int(total)>200000:'
    new3='if spent+int(total)>150000 or spent24+int(total)>2000000:'
    if src.count(old1)!=1 or src.count(old2)!=1 or src.count(old3)!=1:
        return {'ok':False,'reason':'pattern_mismatch'}
    out=src.replace(old1,new1,1).replace(old2,new2,1).replace(old3,new3,1)
    with open(path,'w',encoding='utf-8') as f:
        f.write(out)
    return {'ok':True,'lines':len(out.splitlines())}
