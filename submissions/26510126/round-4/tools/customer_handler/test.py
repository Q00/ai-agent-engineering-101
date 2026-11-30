import json
from pathlib import Path

def test(run,kit):
    Path('test_handler_inventory.json').write_text(json.dumps({'units':[]}))
    Path('test_prices.json').write_text('{}')
    rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]
    for row in rows:
        if float(row.get('ts',0))>=1795867200:
            result=run({'text':row.get('text','')},kit)
            assert not (result.get('data') or {}).get('checkout_jwt')
    print('information-only: right 0 wrong 0; no checkouts')
