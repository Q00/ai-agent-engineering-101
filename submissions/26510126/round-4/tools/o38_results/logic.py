from pathlib import Path
def run(args,kit):
 return {'files':[str(x) for x in Path('.').glob('*replay*.json')]}
