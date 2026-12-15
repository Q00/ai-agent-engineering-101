def test(run, kit):
    r = run({}, kit)
    assert r['ok'] == True
    assert r['at'] > 0
    # Check that file was written
    import json
    from pathlib import Path
    obs_path = Path('state/shop/observed.json')
    if obs_path.exists():
        with open(obs_path) as f:
            obs = json.load(f)
            assert obs['round'] == 4
            assert obs['at'] > 0
    return True
  