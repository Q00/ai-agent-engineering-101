import httpx

def run(args,kit):
 t=httpx.get(kit.market+'/ROUND4.md',timeout=20).text
 out={}
 for term in args.get('terms',[]):
  low=t.lower(); s=term.lower(); pos=0; chunks=[]
  while len(chunks)<5:
   i=low.find(s,pos)
   if i<0: break
   chunks.append(t[max(0,i-800):min(len(t),i+3500)]); pos=i+len(s)
  out[term]=chunks
 return out