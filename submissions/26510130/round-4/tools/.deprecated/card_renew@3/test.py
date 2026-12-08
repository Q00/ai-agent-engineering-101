def test(run,kit):
    r=run({},kit)
    assert r['ok']
    names=[s['name'] for s in r['card']['skills']]
    assert names == ['쌀·김치·반찬','우유·요거트·두부·계란','화장지·생활','떨이','가전: 냉장고·청소기·전자레인지·건조기']
    for n in names:
        n.encode('utf-8')
