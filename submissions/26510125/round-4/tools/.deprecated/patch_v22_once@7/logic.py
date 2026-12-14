import os

def run(args, kit):
    p='shop_agent/logic.py'
    try:
        with open(p,'r',encoding='utf-8') as f:
            lines=f.readlines()
        if len(lines)!=93:
            return {'ok':False,'reason':'line_count','lines':len(lines)}
        old='  if med is None:return None\n'
        new='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))\n'
        if sum(1 for x in lines if x==old)!=1:
            return {'ok':False,'reason':'target_line'}
        lines=[new if x==old else x for x in lines]
        with open(p,'w',encoding='utf-8') as f:f.writelines(lines)
        return {'ok':True,'lines':len(lines)}
    except Exception as e:
        return {'ok':False,'reason':str(e)}
