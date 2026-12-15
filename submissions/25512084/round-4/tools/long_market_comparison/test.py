def test(run,kit):
 compute=run.__globals__['compute'];now=1000000
 def get(path,params=None):
  if path=='/api/catalog':return [{'sku':'S','name':'쌀'}]
  if path=='/api/inventory':return {'units':[{'sku':'S'}]}
  a=params['after'];return {'entries':{100:[{'seq':101,'ts':now-90000,'kind':'join','data':{'pubkey':'w','url':'https://old'}}],101:[{'seq':102,'ts':now-5,'kind':'settle','data':{'sku':'S','shop':'https://old','amount':120,'grade':'B'}},{'seq':103,'ts':now-4,'kind':'settle','data':{'sealed':'x'}}]}.get(a,[])}
 result=compute(get,{'after':100,'skus':['S','X']},now,'https://new','w','n')
 assert result['last_seq']==103 and result['reached_tail'] and not result['complete'] and result['first_timestamp_precedes_cutoff']
 assert result['rows'][0]['grade_prices']['B']['median']==120 and result['rows'][0]['ours']==1 and result['totals']['sealed']==1 and result['rows'][1]['sales']==0
 assert not compute(get,{'after':100,'max_pages':1},now,'https://new','w','n')['reached_tail']
