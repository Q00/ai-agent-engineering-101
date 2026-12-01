import json
from pathlib import Path
def run(args,kit):
 x=json.loads(Path('test_checkout_snapshot.json').read_text()); rows=x['rows']; labels=x['labels']; expect=x['expect']; return {'count':len(rows),'keys':sorted(set().union(*(r.keys() for r in rows))),'history_rows':[(i,r.get('task_id'),r.get('history'),r.get('context_id')) for i,r in enumerate(rows) if r.get('history') or r.get('task_id') or r.get('context_id')][:30], 'label_keys':list(labels.keys()),'expect_keys':list(expect.keys()),'sample':rows[:2]}
