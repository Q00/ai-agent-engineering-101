def run(args, kit):
    path='buy_loop/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(True)
        if len(lines)!=50:
            return {'status':'not_patched','reason':'line_count','lines':len(lines)}
        old1='            spent=0'
        new1='            spent=0;spent24=0'
        old2="if time.time()-float(z.get('ts',0))<=3600:spent+=int(z.get('total',0))"
        new2="if time.time()-float(z.get('ts',0))<=3600:spent+=int(z.get('total',0))\n            if time.time()-float(z.get('ts',0))<=86400:spent24+=int(z.get('total',0))"
        old3='if spent+int(total)>200000:'
        new3='if spent+int(total)>150000 or spent24+int(total)>2000000:'
        if sum(old1 in x for x in lines)!=1 or sum(old2 in x for x in lines)!=1 or sum(old3 in x for x in lines)!=1:
            return {'status':'not_patched','reason':'pattern_mismatch'}
        out=[]
        for x in lines:
            if old1 in x: x=x.replace(old1,new1)
            if old2 in x: x=x.replace(old2,new2)
            if old3 in x: x=x.replace(old3,new3)
            out.append(x)
        if len(out)!=51:
            return {'status':'not_patched','reason':'result_line_count','lines':len(out)}
        with open(path,'w',encoding='utf-8') as f: f.writelines(out)
        return {'status':'patched','lines':len(out)}
    except Exception as e:
        return {'status':'not_patched','reason':str(e)}
