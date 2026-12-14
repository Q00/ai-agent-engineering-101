import re

def test(run,kit):
    f=run.__globals__['terms_for']
    items=[{'sku':'S00011','name':'새벽 도시락 제육'},{'sku':'S00006','name':'도시락'},{'sku':'S00261','name':'생수'}]
    def parse(s):
        out={'bid':None,'grade_bids':{},'discount':False,'upgrade_a':False}
        m=re.search(r'(\d[\d,]*)(천)?\s*원에',s)
        if m:
            n=int(m[1].replace(',',''))*(1000 if m[2] else 1)
            g=re.match(r'([ABC])등급',s)
            if g: out['grade_bids'][g[1]]=n
            else: out['bid']=n
        return out
    def bid(s,sku='S00011'): return f(s,sku,items,parse)['bid']
    listed='상품 목록\nS00011 새벽 도시락 제육 4,500원\nS00006 도시락 4,000원\nS00261 생수 4,000원\n총합 12,500원'
    assert all(bid(listed,x['sku']) is None for x in items)
    line='S00011 2,400원에, S00261 3,100원에'
    assert bid(line)==2400 and bid(line,'S00261')==3100
    assert bid('새벽 도시락 제육 2천원에')==2000
    assert f('S00011 B등급 2,400원에','S00011',items,parse)['grade_bids']=={'B':2400}
    for s in ['S00011 -2,400원에','S00011 2,400원에 예산','예산 S00011 2,400원에','이전 견적 S00011 9,900원에','2,400원에','S00011과 S00006 2,400원에','S00011 2,400원에 S00006','S00011 2,400원에 이하']:
        assert bid(s) is None,s
    assert bid('이전 견적 S00011 9,900원에; 지금 S00011 2,400원에')==2400
