import os

def run(args, kit):
    path='shop_agent/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(keepends=True)
    except Exception as e:
        return {'changed':False,'reason':'read_failed','error':str(e)}
    if len(lines)!=93:
        return {'changed':False,'reason':'line_count','lines':len(lines)}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    matches=[i for i,x in enumerate(lines) if old in x]
    if len(matches)!=1:
        if any('cost*.5' in x for x in lines):
            return {'changed':False,'reason':'already_done','lines':93}
        return {'changed':False,'reason':'target_count','count':len(matches)}
    i=matches[0]
    lines[i]=lines[i].replace(old,new)
    with open(path,'w',encoding='utf-8') as f:
        f.write(''.join(lines))
    return {'changed':True,'line':i+1,'lines':93}
