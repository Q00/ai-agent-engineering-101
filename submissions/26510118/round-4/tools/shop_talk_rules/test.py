from logic import update,phrases,GUIDE,encode,digest

def test(run,k):
 x={'version':4,'msg':{'invoice':'a','invoice_retry':'b','other':'keep'},'faq_invoice':'c','patterns':{'invoice_req':'결제'},'cases':[]}
 before=encode(x);y=update(x);assert phrases(y)==[GUIDE]*3 and phrases(x)==['a','b','c'] and encode(x)==before
 assert y['msg']['other']=='keep' and y['patterns']==x['patterns'] and y['cases']==x['cases'] and update(y)==y
 assert digest(encode(y))!=digest(before) and GUIDE.count('Kiro Select 가구·가전')==1
 for row in (dict(x,version=3),dict(x,faq_invoice=None)):
  try:update(row)
  except ValueError:pass
  else:raise AssertionError('invalid schema accepted')
 assert run({'op':'install'},k)['ok'] is False
 q=run({'op':'verify'},k);assert q['ok'],q
 assert q['checks']['trial_signs']==1 and q['rules_sha256']==run({'op':'preview'},k)['after_sha256']
