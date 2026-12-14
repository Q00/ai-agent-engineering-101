def run(args, kit):
    if kit.testing:
        return {'ok':True,'testing':True}
    path='shop_agent/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(True)
        first=lines[:50]
        second=lines[50:93]
        if len(first)+len(second)!=93 or len(lines)!=93:
            return {'ok':False,'reason':'line_count','lines':len(lines)}
        old='  if med is None:return None'
        new='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
        text=''.join(first+second)
        if 'cost*.5' in text:
            return {'ok':True,'already':True,'lines':93}
        if text.count(old)!=1:
            return {'ok':False,'reason':'target_count','count':text.count(old)}
        text=text.replace(old,new,1)
        with open(path,'w',encoding='utf-8',newline='') as f:
            f.write(text)
        return {'ok':True,'lines':len(text.splitlines())}
    except Exception as e:
        return {'ok':False,'reason':str(e)}
