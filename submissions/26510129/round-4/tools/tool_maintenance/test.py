import io, json
from unittest.mock import patch

def test(run, kit):
    audit = json.dumps({'generated_at': 123, 'tickets': [{'id': 't1', 'tool': 'sample'}]})
    def fake_open(path, *args, **kwargs):
        if path == 'harness/out/tool_audit.json':
            return io.StringIO(audit)
        if path == 'tool_lifecycle.jsonl':
            raise FileNotFoundError(path)
        raise AssertionError(path)
    with patch('builtins.open', fake_open):
        result = run({'action': 'list'}, kit)
        assert isinstance(result['tickets'], list) and result['open'] == 1
        assert 'error' in run({'action': 'record', 'ticket': 't1', 'decision': 'bad'}, kit)
        row = run({'action': 'record', 'ticket': 't1', 'decision': 'kept', 'note': '필요'}, kit)
        assert row['ticket'] == 't1' and row['tool'] == 'sample' and row['decision'] == 'kept'
