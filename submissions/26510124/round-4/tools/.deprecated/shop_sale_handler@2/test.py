def test(run,kit):
    base={'_sale_ready':True,'data':None,'history':[],'_sale_offers':[{'unit_id':'r','sku':'R','name':'햅쌀 씻어나온쌀 5kg','reply':'RPLY'},{'unit_id':'e','sku':'E','name':'무항생제 계란 10구','reply':'EPLY'}], '_sale_all':'ALL'}
    cases=[('쌀 있나요?',{'reply':'RPLY','state':'input_required'}),('햅쌀 가격 알려주세요',{'reply':'RPLY','state':'input_required'}),('계란 있어요?',{'reply':'EPLY','state':'input_required'}),('재고 뭐 있어요?',{'reply':'ALL','state':'input_required'}),('쌀국수 있나요?',{'defer':True}),('쌀 10kg 있나요?',{'defer':True}),('쌀과 계란 알려주세요',{'defer':True}),('쌀 결제서 주세요',{'defer':True})]
    for text,want in cases:
        a=dict(base); a['text']=text
        got=run(a,kit)
        assert got==want,(text,got,want)
