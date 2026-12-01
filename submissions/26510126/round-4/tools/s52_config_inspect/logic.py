import json
from pathlib import Path
def run(args,kit):
 a=json.loads(Path('test_c.json').read_text());return dict(enumerate(a[15:]))
