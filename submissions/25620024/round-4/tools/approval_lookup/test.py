def test(run, kit):
 r=run({'number':'unlikely-approval-identifier-987654321'},kit)
 assert isinstance(r['hits'],list)
