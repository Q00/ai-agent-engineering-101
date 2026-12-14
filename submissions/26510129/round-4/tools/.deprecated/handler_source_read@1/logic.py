from pathlib import Path
def run(args,kit):
 return {p:Path(p).read_text(encoding='utf8') for p in ['handler_v16_logic.py','handler_v16_test.py']}
