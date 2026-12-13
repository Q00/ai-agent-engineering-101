def test(run, kit):
    if not kit.testing: return
    x=run({"text":"테스트"},kit)
    assert x["status"] in (200,201,429)
