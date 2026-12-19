def test(run,kit):
    tx={'hash':'0x'+'1'*64,'from':'0x'+'2'*40,'to':'0x'+'3'*40,'value':hex(3028*10**15)}
    receipt={'status':'0x1'}
    got=run({'mode':'test_verify','transaction':tx,'receipt':receipt,'shop':'0x'+'3'*40,'credit_wei':10**15,'settled_hashes':[]},kit)
    assert got and got['credits']==3028 and got['payer'].lower()==tx['from'].lower()
    assert run({'mode':'test_checksum','address':'0xc7ce7943866f1694b17077b919750d57ee94690b'},kit)=={'address':'0xc7ce7943866F1694b17077B919750d57Ee94690B'}
    assert run({'mode':'test_verify','transaction':tx,'receipt':receipt,'shop':'0x'+'3'*40,'credit_wei':10**15,'settled_hashes':[tx['hash']]},kit) is None
    assert run({'mode':'test_verify','transaction':dict(tx,to='0x'+'4'*40),'receipt':receipt,'shop':'0x'+'3'*40,'credit_wei':10**15,'settled_hashes':[]},kit) is None
