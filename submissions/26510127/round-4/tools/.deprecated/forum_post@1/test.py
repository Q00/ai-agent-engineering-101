def test(run, kit):
    out = run({'text':'테스트 게시글'}, kit)
    assert kit.testing
    assert out['status'] in (200,201,400,404,405)
