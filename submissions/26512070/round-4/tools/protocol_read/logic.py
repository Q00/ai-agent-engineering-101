import httpx

def run(args,kit):
 r=httpx.get(kit.market+'/ROUND4.md',timeout=20); r.raise_for_status(); s=r.text; out={}
 for term in args.get('terms',[]):
  t=str(term); starts=[]; pos=0
  while len(starts)<8:
   i=s.lower().find(t.lower(),pos)
   if i<0: break
   starts.append(s[max(0,i-500):min(len(s),i+1800)]); pos=i+len(t)
  out[t]=starts
 return out
