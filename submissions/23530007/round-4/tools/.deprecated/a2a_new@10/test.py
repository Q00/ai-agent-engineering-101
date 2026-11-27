import time, datetime
def test(run, kit):
    now = time.time(); iso = lambda t: datetime.datetime.utcfromtimestamp(t).isoformat() + 'Z'
    def mk(i, s, n, c, lp, h, g='A', life=96):
        return {'unit': 'u%d' % i, 'sku': s, 'name': n, 'category': c, 'list_price': lp, 'kind': 'food', 'cost': int(lp * 0.3), 'supplied_at': iso(now - (life - h) * 3600), 'expires_at': iso(now + h * 3600), 'grade': g, 'cert': {'unit': 'u%d' % i}}
    U = [mk(1, 'G0467ce40', '햅쌀 5kg', '쌀·잡곡', 25000, 700, 'A', 720), mk(2, 'Gab7c8b3d', '무항생제 계란 20구', '우유·계란·요거트', 9000, 30, 'B'), mk(3, 'Gab7c8b3d', '무항생제 계란 20구', '우유·계란·요거트', 9000, 26, 'C'),
         mk(4, 'G22222222', '실큰두부 300g', '두부·콩나물', 3500, 20, 'A', 24), mk(5, 'G33333333', '국내산 시금치 1kg', '신선야채', 9000, 10, 'C', 48)]
    A = lambda t, noc=False: run({'text': t, 'claimed_from': '시험손님', '_units': U, '_shelf': {}, '_sess': {}, '_last': None, '_pe': {}, '_noc': noc}, kit)
    gr = lambda r: str(r['data'].get('grade') or (r['data'].get('checkouts') or [{}])[0].get('grade'))
    r = A('실큰두부 있나요?'); assert r.get('data') and 'G22222222' in str(r['data']), r
    r = A('시금치 있나요?'); assert '다음 입고' in r['reply'] and not r.get('data'), r
    r = A('계란 주세요'); assert r.get('data') and gr(r) == 'B', r
    r = A('시금치 마감으로 주세요'); assert r.get('data') and 'G33333333' in str(r['data']) and '마감' in r['reply'], r
    r = A('쌀 있나요?'); assert r.get('data'), r
    r = A('고등어 주세요'); assert '고등어' in r['reply'] and '없습니다' in r['reply'], r
