def test(run,kit):
    result=run({'rules':[{'topic':'x'}],'purchase_limits':{'total_qty':7}},kit)
    assert result['ok']
    assert result['content']['rules'][0]['topic']=='x'
