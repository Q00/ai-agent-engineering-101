def test(run,kit):
 import os,hashlib
 g=run.__globals__;reasons=g['reasons'];select=g['select'];stats=g['stats']
 assert reasons({'by':'agent','text':'냉장고 구매할게요 환불 문의','reply':'네'})==['by_agent','missed_buy','complaint']
 assert 'multi_item' in reasons({'text':'냉장고와 세탁기 있나요','reply':'냉장고 있습니다'})
 assert 'multi_item' not in reasons({'text':'냉장고와 세탁기 있나요','reply':'냉장고와 세탁기 없습니다'})
 talk=[{'ts':100+i,'from':'손님'+str(i),'text':'구매하겠습니다','reply':'네','by':'tool'} for i in range(25)]
 out=select(talk,[],200,24);assert len(out)==20 and all('missed_buy' in x['why'] for x in out)
 assert select(talk,out,200,24)==[]
 assert stats(out)['why']['missed_buy']==20
 p='data/testset.jsonl'
 def sha():return hashlib.sha256(open(p,'rb').read()).hexdigest() if os.path.exists(p) else None
 before=sha();r=run({'op':'collect','hours':72,'dry_run':True},kit);assert r['ok'] and r['dry_run'] and sha()==before
