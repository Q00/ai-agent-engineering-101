def test(run,kit):
 r=run({'query':'unlikely-string-2349234'},kit)
 assert 'rows' in r and 'pages' in r
