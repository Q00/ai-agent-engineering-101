def test(run, kit):
    assert run({}, None) == {'ok': False, 'blocked': '간판은 홍보 담당이 자동으로 갱신합니다. 판매매니저는 갱신하지 않습니다.'}
    return {'passed': True}
