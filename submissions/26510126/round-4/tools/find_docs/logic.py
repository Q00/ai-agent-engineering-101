import httpx

def run(args, kit):
    u=kit.market+'/ROUND4.md'
    t=httpx.get(u,timeout=20).text
    k=args.get('keyword','inquir').lower()
    out=[]
    low=t.lower(); i=0
    while True:
        i=low.find(k,i)
        if i<0: break
        out.append(t[max(0,i-500):i+1000]); i+=len(k)
        if len(out)>=10: break
    return {'matches':out,'length':len(t)}
