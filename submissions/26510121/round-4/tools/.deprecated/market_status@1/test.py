def test(run, kit):
    x=run({'paths':['/api/chain','/api/inventory']},kit)
    assert all(v['status'] in (200,401,403) for v in x.values())
