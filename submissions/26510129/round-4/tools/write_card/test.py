def test(run,kit):
 x=run({},kit);d=x['description'];assert x['written'] and x['products']>0 and '현재 재고' not in d and '보증 72시간' in d and '티슈' not in d