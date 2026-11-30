import json
from pathlib import Path
def run(args,kit):
 c=json.loads(Path('card.json').read_text(encoding='utf-8')); return {'first_line':c.get('description','').split('\n')[0]}
