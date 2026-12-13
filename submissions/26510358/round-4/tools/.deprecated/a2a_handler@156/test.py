def test(run, kit):
    assert callable(run) and kit.testing
    for text in ('계란 10구','가자미','손질 가자미 특대 4~6미','계란 20구 말고 계란 10구','섬유유연제와 가자미'):
        r=run({'text':text,'context_id':'t_'+str(len(text))},kit)
        assert isinstance(r,dict) and 'state' in r
    assert isinstance(run({'text':'다시 계란 10구','context_id':'follow'},kit),dict)
    assert isinstance(run({'text':'손질 가자미 특대 4~6미','context_id':'time'},kit),dict)
    assert isinstance(run({'text':'계란 10구와 섬유유연제','context_id':'mixed'},kit),dict)
    return True