def test(run,kit):
 r=run({'tool':'write_plan','file':'logic.py','start':0,'end':20},kit)
 assert r['length']>100 and len(r['text'])==20