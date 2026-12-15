def test(run,kit):
 r=run({'test_units':[{'sku':'c','name':'지나송 웨딩스타일 이중암막커튼','cost':97200,'list_price':136900,'supplied_at':0},{'sku':'c','name':'지나송 웨딩스타일 이중암막커튼','cost':97200,'list_price':136900,'supplied_at':0},{'sku':'c','name':'지나송 웨딩스타일 이중암막커튼','cost':97200,'list_price':136900,'supplied_at':0},{'sku':'v','name':'GAP 쌈채소 모듬','cost':4000,'list_price':6000,'supplied_at':0}]},kit)
 assert r['ok'] and '커튼 3개' in r['text'] and '원가' not in r['text'] and '109,023' in r['text']
