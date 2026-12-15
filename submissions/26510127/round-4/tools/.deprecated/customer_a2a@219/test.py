def test(run, kit):
    result=run({'text':'문의','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(result,dict)
    assert result.get('state') in ('completed','input_required','rejected')
