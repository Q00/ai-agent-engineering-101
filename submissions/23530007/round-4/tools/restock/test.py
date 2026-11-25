import time
from datetime import datetime, timezone, timedelta


def test(run, kit):
    assert run({'_gate': {'units': 170, 'shelf_target': 260, 'scost': 900000, 'cap': 500000, 'ceil': 1500000}}, kit)['gate'] == 'go'
    assert run({'_gate': {'units': 300, 'shelf_target': 260, 'scost': 900000, 'cap': 500000, 'ceil': 1500000}}, kit)['gate'] == 'target'
    now = datetime.now(timezone.utc)
    ok = [{'grade': 'A', 'expires_at': (now + timedelta(hours=40)).isoformat()}] * 3
    assert run({'_v': {'units': ok, 'kind': 'food', 'shh': 48}}, kit)['v'] == 'ok'
    bad = [{'grade': 'A', 'expires_at': (now + timedelta(hours=3)).isoformat()}] * 3
    assert run({'_v': {'units': bad, 'kind': 'food', 'shh': 48}}, kit)['v'] == 'expiry'
    cat = [{'sku': 'S1', 'kind': 'food', 'shelf_hours': 720, 'list_price': 3500, 'category': '과자'},
           {'sku': 'S2', 'kind': 'food', 'shelf_hours': 720, 'list_price': 3900, 'category': '과자'},
           {'sku': 'S3', 'kind': 'food', 'shelf_hours': 720, 'list_price': 3000, 'category': '생수'},
           {'sku': 'S4', 'kind': 'food', 'shelf_hours': 48, 'list_price': 3000, 'category': '채소'},
           {'sku': 'S5', 'kind': 'goods', 'shelf_hours': 0, 'list_price': 3000, 'category': '생활'},
           {'sku': 'S6', 'kind': 'food', 'shelf_hours': 720, 'list_price': 9000, 'category': '면'},
           {'sku': 'S7', 'kind': 'food', 'shelf_hours': 720, 'list_price': 3000, 'category': '면'}]
    f = run({'_f': {'cat': cat, 'have': {'S7': 2}, 'n': 5}}, kit)['f']
    assert f == ['S2', 'S3'], f
    r = run({}, kit)
    assert r.get('test'), r
