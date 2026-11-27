import json, os, time, re
src = open('tools/a2a_one/logic.py', encoding='utf-8').read()
ns = {}
exec(src.replace("CLRX", "CLRX"), ns)
def run(args, kit):
    return ns['run'](args, kit)
