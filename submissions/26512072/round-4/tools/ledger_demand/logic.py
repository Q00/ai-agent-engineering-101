import httpx,collections,time,statistics

def run(args,kit):
 hours=float(args.get('hours',3)); cutoff=time.time()-hours*3600
 with httpx.Client(timeout=25) as c:
  def get(after):
   r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();return r.json()
  last=get(-1)
  if not isinstance(last,list) or not last:return {'rows':0,'top':[],'own':[],'hours':hours}
  end=last[-1]['seq'];lo=0;hi=end
  while lo<hi:
   mid=(lo+hi)//2;page=get(mid)
   if not page or page[0].get('ts',0)>=cutoff:hi=mid
   else:lo=mid+1
  after=max(0,lo-1);rows=[]
  for _ in range(400):
   page=get(after)
   if not isinstance(page,list) or not page:break
   rows.extend(page);new=page[-1].get('seq',after)
   if new<=after:break
   after=new
   if after>=end or len(page)<500:break
 cnt=collections.Counter();prices=collections.defaultdict(list);names={};own=[];samples=[]
 for a in rows:
  if a.get('kind')!='settle' or a.get('ts',0)<cutoff:continue
  d=a.get('data',{});sku=d.get('sku');shop=str(d.get('shop') or '').rstrip('/')
  if shop in (kit.name,str(kit.shop_url).rstrip('/')):own.append(d)
  if sku:cnt[sku]+=1;names[sku]=d.get('name');prices[sku].append(d.get('amount'))
  if args.get('sku')==sku:samples.append(a)
 return {'last_seq':after,'rows':len(rows),'hours':hours,'truncated':after<end,'own':own,'samples':samples[-10:],'top':[{'sku':s,'name':names[s],'count':n,'median_price':statistics.median([p for p in prices[s] if isinstance(p,(int,float))]) if any(isinstance(p,(int,float)) for p in prices[s]) else None} for s,n in cnt.most_common(35)]}
