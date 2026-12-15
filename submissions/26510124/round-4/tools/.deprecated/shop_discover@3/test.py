def test(run, kit):
    r = run({}, kit)
    assert 'ok' in r
    import json
    from pathlib import Path
    obs_path = Path('state/shop/observed.json')
    if obs_path.exists():
        with open(obs_path) as f:
            obs = json.load(f)
            assert obs['round'] == 4
            assert 'money' in obs
    return True
