import httpx
def run(args,kit):
 s=httpx.get(kit.market+'/ROUND4.md').text
 out={}
 for term in args['terms']:
  i=s.lower().find(term.lower()); out[term]=s[max(0,i-300):i+3500] if i>=0 else ''
 return out