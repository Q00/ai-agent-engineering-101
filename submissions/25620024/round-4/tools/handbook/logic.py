import re

def sections(content):
    matches=list(re.finditer(r'^##[ \t]+([^\n\r]+)[ \t]*\r?$', content, re.M))
    return [(m.group(1).strip(), content[m.start():(matches[i+1].start() if i+1<len(matches) else len(content))].strip()) for i,m in enumerate(matches)]

def select(content, section):
    parts=sections(content)
    for name, text in parts:
        if section and name == section:
            return {'text': text[:3500]}
    summary=next((text for name,text in parts if name=='요약'), '')
    return {'sections':[name for name,text in parts], 'text':summary[:3500]}

def run(args, kit):
    with open('hq/handbook.md', encoding='utf-8') as f:
        return select(f.read(), args.get('section'))
