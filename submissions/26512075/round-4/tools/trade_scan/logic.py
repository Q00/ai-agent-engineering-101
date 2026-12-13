import httpx,collections,time

def summarize(rows,cat,terms=None,shop=None):
 names={x['sku']:x.get('name') for x in cat if isinstance(x,dict) and 'sku' in x}; counts=collections.Counter(); examples=collections.defaultdict(list); kinds=collections.Counter(); sealed=0; own=0; own_sealed=0
 for row in rows:
  kinds[row.get('kind','?')]+=1; d=row.get('data') or {}
  if row.get('kind') not in ('settle','settled','sale','deal') or not isinstance(d,dict): continue
  if shop and d.get('shop')==shop:
   own+=1
   if d.get('sealed'): own_sealed+=1
  if d.get('sealed'): sealed+=1; continue
  sku=d.get('sku') or d.get('item'); p=d.get('price') or d.get('amount')
  if isinstance(sku,str) and type(p)==int and p>0:
   name=names.get(sku) or ''
   if terms and not any(t.lower() in name.lower() for t in terms): continue
   counts[sku]+=1
   examples[sku].append({'price':p,'ts':row.get('ts'),'seq':row.get('seq'),'unit':d.get('unit'),'grade':d.get('grade'),'qty':1 if isinstance(d.get('unit'),str) else None})
 return {'entries':len(rows),'first_seq':rows[0].get('seq') if rows else None,'last_seq':rows[-1].get('seq') if rows else None,'kinds':dict(kinds),'sealed_settlements':sealed,'own_shop':shop,'own_settlements_in_scanned_entries':own,'own_sealed_in_scanned_entries':own_sealed,'own_count_scope':'scanned entries only, not all round','top':[{'sku':s,'name':names.get(s),'count':v,'examples':examples[s][-10:][::-1]} for s,v in counts.most_common(25)]}
def run(args,kit):
 n=args.get('limit',500); terms=args.get('terms')
 if type(n)!=int or not 1<=n<=3000: raise ValueError('invalid limit')
 if terms is not None and (not isinstance(terms,list) or any(not isinstance(t,str) or not t for t in terms)): raise ValueError('invalid terms')
 rows=[]; after=-n
 with httpx.Client(timeout=25) as c:
  for _ in range(8):
   r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after}); r.raise_for_status(); batch=r.json()
   if not isinstance(batch,list): raise ValueError('ledger invalid')
   if rows: batch=[x for x in batch if x.get('seq',0)>after]
   if not batch: break
   rows.extend(batch)
   if len(rows)>=n: break
   nxt=batch[-1].get('seq')
   if type(nxt)!=int or nxt==after: break
   after=nxt
  s=c.get(kit.market.rstrip('/')+'/api/catalog'); s.raise_for_status(); cat=s.json()
 out=summarize(rows[-n:],cat,terms,kit.name); out['requested']=n; out['now']=time.time(); return out
