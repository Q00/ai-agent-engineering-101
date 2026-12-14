from pathlib import Path
from hashlib import sha256
for n,h in (('shop_pub_a2','33c58c565d3d7c65314291ec5b0e6c31b0191ef1c0f04a783881a86515a2a4f0'),('shop_pub_b','dde88cb3c024315c87da3fbd6db4d7eb3c4348a329121d0eaa729d52d9c9276c'),('shop_cdeep','6adf3ac291ba6eb90646a6e9377d36f77023ea20ff054bd0bfa7efa7cbff7b1f'),('shop_bstep','eb0af89ec1759ff5a302e67b477f048a4704c0b04062ecadc0f6896446a80bd7'),('shop_sale','92bf75de3603639870df2043ef2d75cf9e4df1189d206572a0241244c74a5e0a')):
 b=Path('tools/'+n+'/logic.py').read_bytes()
 if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')
 exec(compile(b,'<'+n+'>','exec'),globals())
def run(a,k):
 op=a.get('op','preview');sku=a.get('sku','')
 if op=='card':
  x=card()
  if not k.testing:Path('card.json').write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  return dict(ok=True,name=x['name'],persisted=not k.testing)
 if op not in ('preview','post') or not isinstance(sku,str) or sku and not re.fullmatch('g[0-9a-f]{8}',sku,re.I):return fail('bad_args')
 if k.testing:return fail('sandbox_no_publish')
 try:
  path=P/'publicity.jsonl'
  def select(c,hdr,rows):
   r=c.get(B+'/api/inventory',headers=hdr);r.raise_for_status()
   p=json.loads((P/'policy.json').read_text());categories=[CATS_FIX.get(x,x) for x in json.loads((P/'talk_rules.json').read_text())['categories']];lock=P/'checkout_locks.json';held=json.loads(lock.read_text()) if lock.exists() else {}
   t=int(time.time());return make(r.json(),sku,p,categories,held,rows,t),t
  def read_rows(stream):return [json.loads(line) for line in stream if line.strip()]
  with httpx.Client(timeout=6,trust_env=False) as c:
   hdr={'Authorization':'Bearer '+k.token('shop')}
   if op=='preview':
    if path.exists():
     with path.open() as f:
      fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB);rows=read_rows(f)
    else:rows=[]
    return select(c,hdr,rows)[0]
   with path.open('a+') as stream:
    fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);stream.seek(0);x,t=select(c,hdr,read_rows(stream))
    if not x['ok']:return x
    def write(row):
     stream.write(json.dumps(row,ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())
    row={key:x[key] for key in ('unit','sku','text')};row['at']=t;write(dict(row,state='attempt'))
    r=c.post(B+'/api/forum',headers=hdr,json={'text':x['text'],'refs':[]})
    if r.status_code==429:return fail('market_cooldown',wait=r.json().get('wait'))
    r.raise_for_status();post=r.json()['post'];write(dict(row,state='posted',post=post))
    return dict(ok=True,post=post,text=x['text'],sku=x['sku'],next_at=t+x['interval_seconds'])
 except Exception as e:return fail(type(e).__name__)
