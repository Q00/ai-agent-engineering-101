"""Process-local transport pacing; preserves supply payloads and confirmation calls."""
import functools,threading,time

def install(httpx_module=None, *, clock=time.monotonic, sleep=time.sleep):
 if httpx_module is None:
  import httpx as httpx_module
 cls=httpx_module.Client
 if getattr(cls.post,'owner_supply_pacing',False):return
 original=cls.post
 lock=threading.Lock()
 last=[None]
 @functools.wraps(original)
 def post(self,url,*args,**kwargs):
  payload=kwargs.get('json')
  quote=(str(url).rstrip('/')=='https://market.ourolabs.ai/api/supply' and isinstance(payload,dict)
         and 'sku' in payload and 'qty' in payload and 'quote' not in payload)
  if quote:
   with lock:
    if last[0] is not None:
     gap=10.1-(clock()-last[0])
     if gap>0:sleep(gap)
    last[0]=clock()
    return original(self,url,*args,**kwargs)
  return original(self,url,*args,**kwargs)
 post.owner_supply_pacing=True
 cls.post=post
