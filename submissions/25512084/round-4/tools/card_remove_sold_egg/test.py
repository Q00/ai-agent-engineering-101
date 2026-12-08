def test(run, kit):
    import json
    from pathlib import Path
    p = Path('card.json')
    p.write_text(json.dumps({'description':'한계란 20구 C 4,050(12/1 15:47); 남은 재고','skills':[{'id':'fresh_food','description':'취나물, 20구 계란, 40구 계란, 총각김치','tags':['20구','40구']}, '취나물, 20구 계란, 40구 계란'], 'other':1}, ensure_ascii=False))
    r = run({}, kit)
    c = json.loads(p.read_text())
    assert r['ok'] and '한계란 20구' not in c['description'] and c['other']==1
    assert c['skills'][0]['tags']==['40구'] and '20구 계란' not in c['skills'][1]
