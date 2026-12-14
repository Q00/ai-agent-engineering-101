def run(args, kit):
    path='buy_loop/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f: text=f.read()
        if 'spent24=0' in text and 'spent24+int(total)>2000000' in text:
            return {'changed':False,'reason':'already_patched'}
        a='            spent=0'
        b="if time.time()-float(z.get('ts',0))<=3600:spent+=int(z.get('total',0))"
        c='if spent+int(total)>200000:'
        if text.count(a)!=1 or text.count(b)!=1 or text.count(c)!=1:
            return {'changed':False,'reason':'pattern_mismatch'}
        text=text.replace(a,'            spent=0;spent24=0',1)
        text=text.replace(b,b+'\n            if time.time()-float(z.get(\'ts\',0))<=86400:spent24+=int(z.get(\'total\',0))',1)
        text=text.replace(c,'if spent+int(total)>150000 or spent24+int(total)>2000000:',1)
        with open(path,'w',encoding='utf-8') as f:f.write(text)
        return {'changed':True,'lines':len(text.splitlines())}
    except Exception as e:
        return {'changed':False,'error':str(e)}
