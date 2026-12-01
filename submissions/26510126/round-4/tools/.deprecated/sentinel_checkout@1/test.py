def test(run,kit):
 result=run({'index':57},kit)
 assert result['isolated'] and 'signed' in result
