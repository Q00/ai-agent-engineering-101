import os

def run(args, kit):
    path='shop_agent/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(True)
        if any('cost*.5' in x for x in lines):
            return {'status':'already_patched','lines':len(lines)}
        if len(lines)!=93:
            return {'status':'not_patched','reason':'line_count','lines':len(lines)}
        old='if med is None:return None'
        new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
        hits=[i for i,x in enumerate(lines) if old in x]
        if len(hits)!=1:
            return {'status':'not_patched','reason':'target_count','count':len(hits)}
        i=hits[0]
        lines[i]=lines[i].replace(old,new)
        with open(path,'w',encoding='utf-8') as f:
            f.writelines(lines)
        return {'status':'patched','lines':len(lines)}
    except Exception as e:
        return {'status':'not_patched','reason':str(e)}
