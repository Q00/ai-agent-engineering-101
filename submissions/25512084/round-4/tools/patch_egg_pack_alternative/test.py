def test(run,kit):
    from pathlib import Path
    if Path('data/merchant_switch.py').exists():
        r=run({'mode':'dry_run'},kit)
        assert r['ok'] and r['checks']==8 and not r['applied']
    else:
        assert run({'mode':'invalid'},kit)=={'ok':False,'error':'invalid mode'}
