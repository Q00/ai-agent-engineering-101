from pathlib import Path
def run(args,kit):
 return {'tail':Path('tools/customer_handler/test.py').read_text()[-7000:]}
