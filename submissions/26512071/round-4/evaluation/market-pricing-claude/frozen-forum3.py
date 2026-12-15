import os,time,json,hashlib,httpx
P='forum_engagement_state.json'
def PRICE():
 try:
  with open('kimchi_price_policy.json',encoding='utf8') as f:p=json.load(f)
  if isinstance(p,dict) and p.get('schema')=='kimchi-price-policy-v1' and p.get('sku')=='G02f9f99c' and p.get('currency')=='credits' and type(p.get('price')) is int and p['price']>0 and isinstance(p.get('owner_request'),str) and p['owner_request'].strip():return p['price']
 except Exception:pass
 return None
def audited():
 try:
  with open('forum_engagement_audit.json',encoding='utf8') as f:a=json.load(f)
  with open('tools/forum_engagement/logic.py','rb') as f:h=hashlib.sha256(f.read()).hexdigest()
  return a.get('logic_sha256')==h
 except Exception:return False
def run(args,kit):
 if kit.testing and P=='forum_engagement_state.json':return {'status':'test_guard'}
 try:
  with open('evaluation/forum-engagement-claude/frozen-v1-source.py','rb') as f:b=f.read()
  if hashlib.sha256(b).hexdigest()!='937cff5a077520642f9a5ad76da33256ac9de59fb8513fabd6fd8888cf1cb2af':return {'status':'hold','reason':'source hash mismatch'}
  s=b.decode('utf8').replace('\r\n','\n')
  patches=[("lock=P+'.lock'; fd=None", "lock=P+'.lock'; fd=None; acquired=False"), ("  except FileExistsError:\n   if time.time()-os.stat(lock).st_mtime<=600: return {'status':'hold','reason':'busy'}\n   os.unlink(lock); fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)\n  os.close(fd); fd=None", "  except FileExistsError: return {'status':'hold','reason':'busy'}\n  acquired=True\n  os.close(fd); fd=None"), ("if os.path.exists(lock) and fd is None: os.unlink(lock)", "if acquired: os.unlink(lock)"), ("if any(a.get('text')==text for a in attempts): return {'status':'hold','reason':'duplicate'}", "if kind=='ad' and any(a.get('kind')=='ad' and a.get('text')==text for a in attempts): return {'status':'hold','reason':'duplicate'}"), ("  if thread is None:\n", "  import unicodedata\n  normalized=unicodedata.normalize('NFKC',lead)\n  if re.search(r'(?<![A-Za-z])[A-D](?![A-Za-z])|등급|grades?|[a-d]급|특급|상급|최상|프리미엄',normalized,re.I): return {'status':'hold','reason':'invalid grade claim'}\n  if thread is None:\n"), ("   return {'status':'ok','baseline':s['baseline'],'coverage_gap':len(rows)==100,'new_buyer_posts':fresh,'open_threads':opened,'facts':fact,'quota':quota,'pending':len(pending)}", "   freshids={x['id'] for x in fresh}\n   combined={x['id']:x for x in opened+fresh}\n   summary=[{'id':x['id'],'author':str(x.get('author') or '')[:80],'ts':x.get('ts'),'thread':x.get('thread'),'new':x['id'] in freshids,'text':x['text'][:180]} for x in sorted(combined.values(),key=lambda x:x['id'],reverse=True)[:12]]\n   out={'status':'ok','facts':fact,'quota':quota,'pending':len(pending),'baseline':s['baseline'],'coverage_gap':len(rows)==100,'recent':summary,'new_count':len(fresh),'open_count':len(opened),'omitted':max(0,len(combined)-len(summary))}\n   while len(json.dumps(out,ensure_ascii=False))>5500 and out['recent']:\n    out['recent'].pop(); out['omitted']+=1\n   if len(json.dumps(out,ensure_ascii=False))>5500: return {'status':'hold','reason':'summary too large'}\n   return out"), ("price=c.get('list_price')","price=PRICE()")]
  for old,new in patches:
   if s.count(old)!=1:return {'status':'hold','reason':'patch mismatch'}
   s=s.replace(old,new,1)
  g={'PRICE':PRICE};exec(compile(s,'frozen-forum-v1','exec'),g)
  g.update(P=P,httpx=httpx,time=time,os=os,audited=audited)
  return g['run'](args,kit)
 except Exception as e:return {'status':'hold','reason':str(e)[:200]}
