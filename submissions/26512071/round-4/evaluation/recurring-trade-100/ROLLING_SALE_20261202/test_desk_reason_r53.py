"""r53: desk_said() keeps the market's reason and masks secrets. Offline; loads only the function source."""
import ast, json, re, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = (HERE / 'staged' / 'market_runtime.py').read_text(encoding='utf-8')
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'desk_said')
ns = {'re': re, 'json': json}
exec(compile(ast.Module([fn], []), 'desk_said', 'exec'), ns)
desk_said = ns['desk_said']


class T(unittest.TestCase):
    def test_json_message(self):
        t = 'HTTP 503: {"error":{"message":"the model desk is out of budget for today","type":"model_desk"}}'
        self.assertEqual(desk_said(t), 'the model desk is out of budget for today')

    def test_plain_text(self):
        self.assertEqual(desk_said('HTTP 503: upstream   provider\nunavailable'), 'upstream provider unavailable')

    def test_string_error(self):
        self.assertEqual(desk_said('HTTP 503: {"error":"busy"}'), 'busy')

    def test_masks_secrets(self):
        t = ('HTTP 503: Bearer abc.def token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig at https://x.y/z?k=1 '
             'key ' + 'A' * 40)
        out = desk_said(t)
        for bad in ('abc.def', 'eyJhbGci', 'https://', 'A' * 40):
            self.assertNotIn(bad, out)

    def test_limit_and_bad_input(self):
        self.assertLessEqual(len(desk_said('HTTP 503: ' + 'word ' * 200)), 160)
        self.assertEqual(desk_said(None), 'None')

    def test_wired_only_for_unknown_http(self):
        self.assertIn("said = desk_said(text) if (status and reason == 'model_desk_request_failed') else ''", src)
        self.assertIn("'; desk_said=' + said if said else ''", src)


if __name__ == '__main__':
    unittest.main()
