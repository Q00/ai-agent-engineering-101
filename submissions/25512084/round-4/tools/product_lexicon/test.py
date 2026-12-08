import json
def test(run, kit):
 out = run({'mode': 'build'}, kit)
 assert out.get('ok') is True, out
 r = run({'mode': 'resolve', 'query': '한계란 20구'}, kit)
 assert r.get('ok') is True, r
 assert r.get('candidates'), r
 r2 = run({'mode': 'resolve', 'query': '새청무 5kg'}, kit)
 assert r2.get('ok') is True, r2
 assert r2.get('candidates'), r2
 r3 = run({'mode': 'resolve', 'query': ''}, kit)
 assert r3.get('ok') is False, r3
