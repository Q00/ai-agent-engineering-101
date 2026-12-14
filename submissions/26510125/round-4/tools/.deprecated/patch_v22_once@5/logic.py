import os

def run(args, kit):
    path='shop_agent/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(True)
        if len(lines)!=93:
            return {'changed':False,'reason':'line_count','lines':len(lines)}
        old='  if med is None:return None\n'
        new='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))\n'
        if lines.count(old)!=1:
            return {'changed':False,'reason':'target_count','count':lines.count(old)}
        lines[lines.index(old)]=new
        with open(path,'w',encoding='utf-8') as f:
            f.writelines(lines)
        return {'changed':True,'lines':len(lines)}
    except Exception as e:
        return {'changed':False,'error':str(e)}
