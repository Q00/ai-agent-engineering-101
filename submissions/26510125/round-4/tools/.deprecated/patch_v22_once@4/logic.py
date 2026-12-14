import os

def run(args, kit):
    path='shop_agent/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(True)
    except Exception as e:
        return {'changed':False,'error':str(e)}
    if len(lines)!=93:
        return {'changed':False,'lines':len(lines)}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    hits=[i for i,x in enumerate(lines) if old in x]
    if len(hits)!=1:
        return {'changed':False,'target_hits':len(hits)}
    i=hits[0]
    lines[i]=lines[i].replace(old,new,1)
    with open(path,'w',encoding='utf-8') as f:
        f.writelines(lines)
    return {'changed':True,'lines':len(lines),'line':i+1}
