def test(run,kit):
 r=run({'text':'가격 문의','data':{},'task':'t'},kit); assert r['state'] in ('input_required','rejected','completed')