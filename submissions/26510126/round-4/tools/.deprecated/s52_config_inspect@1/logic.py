import json
from pathlib import Path
def run(args,kit):
 a=json.loads(Path('test_c.json').read_text());return {'all':list(enumerate(a)),'Y':list(enumerate(a[15:]))}
