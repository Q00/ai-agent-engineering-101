def test(run, kit):
    ok=run({'item':'생수','task_id':'t1'},kit)
    assert ok['state']=='completed'
    assert ok['data']['checkout_jwt']
    bad=run({'item':'없는상품','task_id':'t2'},kit)
    assert bad['state']=='rejected'
    low=run({'item':'water','price':1,'task_id':'t3'},kit)
    assert low['state']=='rejected'
