def test(run, kit):
    g = run.__globals__
    store = {'obj': None, 'status': 'missing'}
    def fake_load():
        return store['obj'], store['status']
    def fake_save(obj):
        import json
        store['obj'] = json.loads(json.dumps(obj))
        store['status'] = 'ok'
    g['load_file'] = fake_load
    g['save_file'] = fake_save
    store['backups'] = 0
    def fake_backup():
        store['backups'] += 1
        return True
    g['backup_bad'] = fake_backup

    r = run({}, kit)
    assert r['ok'] is True and r['written'] is True, r
    c = r['content']['G08f8a849']
    assert c['A'] == 18300 and c['B'] == 17900 and c['C']['ask'] == 12500, r
    r2 = run({}, kit)
    assert r2['ok'] is True and r2['written'] is False, r2

    # unparseable -> defaults
    store['obj'], store['status'] = None, 'bad'
    r3 = run({}, kit)
    assert r3['written'] is True and r3['content']['G08f8a849']['B'] == 17900

    # partial: keep existing (higher) A, add missing B and C, keep other SKUs
    store['obj'], store['status'] = {'G08f8a849': {'A': 19000}, 'Gx': {'A': 5}}, 'ok'
    r4 = run({}, kit)
    c = r4['content']['G08f8a849']
    assert r4['written'] is True and c['A'] == 19000 and c['B'] == 17900 and c['C']['haggle_min'] == 12500
    assert r4['content']['Gx'] == {'A': 5}
    r5 = run({}, kit)
    assert r5['written'] is False
    test_extra(run, kit, store)


def test_extra(run, kit, store):
    # unparseable file is backed up before defaults are written
    store['backups'] = 0
    store['obj'], store['status'] = None, 'bad'
    r = run({}, kit)
    assert r['written'] is True and store['backups'] == 1, r

    # non-dict rice rows plus another SKU: the other SKU survives
    store['obj'], store['status'] = {'G08f8a849': 'junk', 'Gy': {'A': 7, 'C': {'ask': 3}}}, 'ok'
    r = run({}, kit)
    c = r['content']['G08f8a849']
    assert r['ok'] is True and r['written'] is True, r
    assert c['A'] == 18300 and c['B'] == 17900 and c['C']['ask'] == 12500, r
    assert r['content']['Gy'] == {'A': 7, 'C': {'ask': 3}}, r

    # dict without G08f8a849: rice added, other keys kept
    store['obj'], store['status'] = {'Gz': {'B': 9}}, 'ok'
    r = run({}, kit)
    c = r['content']['G08f8a849']
    assert r['written'] is True and c['A'] == 18300 and c['C']['haggle_min'] == 12500, r
    assert r['content']['Gz'] == {'B': 9}, r
    r2 = run({}, kit)
    assert r2['written'] is False, r2
