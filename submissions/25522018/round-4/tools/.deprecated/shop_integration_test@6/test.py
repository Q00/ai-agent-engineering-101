def test(run,kit):
 result=run({},kit)
 assert result['ok'] and len(result['checks'])==12
