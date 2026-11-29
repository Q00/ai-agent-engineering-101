from pathlib import Path
def run(args,kit):
 p=Path('prices.json').read_text(encoding='utf-8');Path('test_prices.json').write_text(p,encoding='utf-8');return {'ok':True}
