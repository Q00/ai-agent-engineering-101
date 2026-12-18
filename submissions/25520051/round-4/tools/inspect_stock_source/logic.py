from pathlib import Path
def run(args,kit):
 p=Path('tools/.deprecated')
 return {str(x):x.read_text(encoding='utf-8') for pat in ('post_stock@8/logic.py','answer_buyer@5/logic.py') for x in p.glob(pat)}