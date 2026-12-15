def test(run, kit):
 result=run({'query':'unlikely-string-2349234'},kit)
 assert 'rows' in result
