def test(run,kit):
    result=run({'mode':'dry_run'},kit)
    assert result['ok'] and result['cases']==7 and not result['applied']