def test(run, kit):
    r = run({'q': ['settle'], 'pages': 1, 'n': 1}, kit)
    assert 'matches' in r
