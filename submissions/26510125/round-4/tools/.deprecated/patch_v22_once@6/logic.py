import os

def run(args, kit):
    p='shop_agent/logic.py'
    try:
        with open(p,encoding='utf-8') as f:
            lines=f.read().splitlines()
        if len(lines)!=93:
            return {'ok':False,'reason':'line_count','lines':len(lines)}
        old='  if med is None:return None'
        new='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
        hits=[i for i,x in enumerate(lines) if x==old]
        if len(hits)!=1:
            return {'ok':False,'reason':'target_count','count':len(hits)}
        lines[hits[0]]=new
        with open(p,'w',encoding='utf-8',newline='') as f:
            f.write('\n'.join(lines)+'\n')
        return {'ok':True,'lines':93,'changed':hits[0]+1}
    except Exception as e:
        return {'ok':False,'reason':str(e)}
