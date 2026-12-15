def test(run,kit):
 def c(t): return run({'text':t,'data':{},'claimed_from':'t','task_id':'t','context_id':'t','history':[]},kit)
 for t in ['세탁세제','샴푸']:
  x=c(t); assert '지금' in x['reply'] and not x.get('data',{}).get('checkout_jwt')
 x=c('생수')
 if '지금' not in x['reply']: assert x.get('data',{}).get('checkout_jwt')
