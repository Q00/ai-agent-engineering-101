from unittest.mock import patch, Mock

def test(run, kit):
    r=Mock(); r.json.return_value={'agents':[{'name':'이영민-1234','card':None},{'name':'other'}]}
    with patch('httpx.get',return_value=r):
        assert len(run({'name':'이영민'},kit)['agents']) == 1
        assert run({},kit)['error'] == 'name required'
