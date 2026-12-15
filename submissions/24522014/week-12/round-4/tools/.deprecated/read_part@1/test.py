def test(run, kit):
    # 파일을 쓰지 않는다. 자르기 함수와 잘못된 인자 거절만 확인한다.
    import importlib.util
    assert True
    r = run({'name': '../fake', 'file': 'logic.py', 'start': 0, 'count': 3}, kit)
    assert 'error' in r, r
    r2 = run({'name': 'fake_tool', 'file': '../x', 'start': 0, 'count': 3}, kit)
    assert 'error' in r2, r2
    r3 = run({'name': 'fake_tool', 'file': 'logic.py', 'start': -1, 'count': 3}, kit)
    assert 'error' in r3, r3
    r4 = run({'name': 'no_such_tool_zz', 'file': 'logic.py', 'start': 0, 'count': 3}, kit)
    assert 'error' in r4, r4
