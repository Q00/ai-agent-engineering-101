import json, os

def test(run, kit):
    r=run({'date':'2026-11-27','topic':'test','instruction':'one'},kit)
    assert r['ok'] and r['policy'][-1]['instruction']=='one'
    r=run({'date':'2026-11-28','topic':'test','instruction':'two'},kit)
    assert len([x for x in r['policy'] if x['topic']=='test'])==1
    assert [x for x in r['policy'] if x['topic']=='test'][0]['instruction']=='two'
