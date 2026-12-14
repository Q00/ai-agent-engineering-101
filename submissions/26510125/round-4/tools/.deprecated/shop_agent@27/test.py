def test(run,kit):
    r=run({'text':'없는상품'},kit);assert '없음' in r['reply']
    r=run({'text':'두부'},kit);assert r.get('data',{}).get('checkout_jwt') or '없음' in r['reply']
    r=run({'text':'쌀 1000 크레딧'},kit);assert r.get('data',{}).get('price',0)>=1
    r=run({'text':'계란 한 판'},kit);assert '우유' not in r['reply'] and '두유' not in r['reply']
    r=run({'text':'생수'},kit);assert '크레딧' in r['reply'] or '없음' in r['reply']
    r=run({'text':'쌀 100 크레딧'},kit);assert 'checkout_jwt' in r.get('data',{}) or '없음' in r['reply']
    r=run({'text':'토퍼'},kit);assert '크레딧' in r['reply'] or '없음' in r['reply']
    r=run({'text':'체결 없는 상품'},kit);assert r.get('data',{}).get('price',0)>=1 or '없음' in r['reply']
    r=run({'text':'깎아 주세요 100 크레딧'},kit);assert '크레딧' in r['reply'] or '없음' in r['reply']
    r=run({'text':'새청무 쌀 그걸로'},kit);assert r.get('data',{}).get('item')=='G08f8a849' or '없음' in r['reply']