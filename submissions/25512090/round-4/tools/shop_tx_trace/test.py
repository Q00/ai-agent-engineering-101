def test(run, kit):
    out = run({'tx_hashes': []}, kit)
    assert isinstance(out, dict)
    assert out.get('count') == 0
    return True
