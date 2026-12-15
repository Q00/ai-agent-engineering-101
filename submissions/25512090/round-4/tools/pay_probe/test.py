def test(run, kit):
    r = run({"address": "0x70e708a7264e1f4e98acb3d313be1815841fd616", "wei": 0}, kit)
    assert isinstance(r, dict) and "ok" in r, r
    return True
