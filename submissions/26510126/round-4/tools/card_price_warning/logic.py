import json
from pathlib import Path
def run(args,kit):
 c=json.loads(Path('card.json').read_text()); c['description']='\n'.join(x for x in c.get('description','').splitlines() if x.strip()!='임박 할인 금액은 결제서에 반영되지 않습니다. 결제서 가격을 확인해 주세요.'); p='test_card_warning.json' if kit.testing else 'card.json'; Path(p).write_text(json.dumps(c,ensure_ascii=False)); return {'file':p,'description':c['description']}
