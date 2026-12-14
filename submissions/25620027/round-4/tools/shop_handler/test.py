from logic import buying_text,preview
def test(run,kit):
    assert buying_text('G11111111 결제서를 보내주세요','G11111111')
    row={'grade':'B','cost':1,'unit':'unit','name':'식품','sku':'G11111111','list_price':10000}
    assert '7,500원' in preview([row],lambda _: {'price':7500,'floor':5500},1000)['lines'][0]
