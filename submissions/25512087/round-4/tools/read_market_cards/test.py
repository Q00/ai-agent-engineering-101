def test(run,kit):
 r=run({'paths':['/ROUND4.md']},kit)
 assert r['/ROUND4.md']['status']==200
