def test(run,kit):
 r=run({'text':'가격 문의','data':{},'task':'t'},kit); assert r['state'] in ('input_required','rejected','completed')
 r=run({'text':'G0026722f 구매합니다','data':{},'task':'t'},kit); assert r['state'] in ('input_required','rejected','completed')
 r=run({'text':'문의','data':{'intent':'buy','sku':'G0026722f'},'task':'t'},kit); assert r['state'] in ('input_required','rejected','completed')
 r=run({'text':'문의','data':{'intent':'buy','sku':'G0026722f','price':4499},'task':'t'},kit); assert r['state']=='rejected' or r['state']=='input_required'