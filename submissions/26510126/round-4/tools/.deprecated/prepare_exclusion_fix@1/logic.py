from pathlib import Path

def run(args,kit):
 p=Path('customer_handler_v93_impl.py').read_text(encoding='utf-8')
 # Explicit exclusion is removed only from name matching; all other deny guards remain.
 needle=" compact=norm(text);requested=set("
 assert needle in p
 p=p.replace(needle," excluded=re.findall(r'([가-힣]{2,})\\s*(?:말고|제외)',text)\n matchtext=re.sub(r'[가-힣]{2,}\\s*(?:말고|제외)', '', text)\n compact=norm(matchtext);requested=set(",1)
 p=p.replace("words=re.findall(r'[가-힣A-Za-z0-9]+',text);stop=", "words=re.findall(r'[가-힣A-Za-z0-9]+',matchtext);stop=",1)
 p=p.replace(" named=[u for u in units if u.get('sku') in requested]", " named=[u for u in units if u.get('sku') in requested and not any(x in str(u.get('name','')) for x in excluded)]\n requested={u.get('sku') for u in named}",1)
 # Only clear the exclusion text, preserving every other conservative guard.
 p=p.replace(" asked=re.search("," original_text=text\n text=matchtext\n asked=re.search(",1)
 Path('test_handler_choice_logic.py').write_text(p,encoding='utf-8')
 return {'ok':True,'excluded_logic':True}
