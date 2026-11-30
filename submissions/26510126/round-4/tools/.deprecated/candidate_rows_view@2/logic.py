import json
from pathlib import Path


def run(args, kit):
    if args.get('source') == 'compare':
        comparison = json.loads(Path('test_compare_signing.json').read_text(encoding='utf-8'))
        rows = []
        for row in comparison:
            result = row['candidate']
            payload = result.get('payload')
            if payload:
                rows.append({'index': row['index'], 'text': row['text'], 'label': row.get('label'), 'item': payload['item'], 'unit': payload['unit'], 'grade': payload['claim'], 'price': payload['price'], 'reply': result['reply']})
    else:
        saved = json.loads(Path('test_o18_candidate_replay.json').read_text(encoding='utf-8'))
        rows = [row for row in saved if row.get('new')]
    offset = int(args.get('offset', 0))
    limit = int(args.get('limit', 3))
    return {'total': len(rows), 'rows': rows[offset:offset + limit]}
