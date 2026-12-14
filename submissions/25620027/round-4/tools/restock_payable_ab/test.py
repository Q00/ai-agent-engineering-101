def test(run,kit):
    assert run({},kit)['mode']=='current payable A/B units using existing checkout price'
