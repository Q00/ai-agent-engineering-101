from pathlib import Path

def run(args, kit):
    source = Path('tools/customer_handler/logic.py').read_text(encoding='utf-8')
    anchor = ' text=matchtext\n asked='
    assert source.count(anchor) == 1
    source = source.replace(anchor, " text=re.sub(r'(?:전에|지난번에)\\s+[^.!?]{0,100}?(?:없다고|없다)\\s*(?:하셨는데|하셨지요|하셨죠)[,.]?\\s*', '', matchtext)\n asked=")
    source = source.replace('|작은|작게|소량|', '|작은|작게|').replace('|작은|작게|이상|', '|작은|작게|이상|')
    # Preserve the ambiguity gate when the current request asks for a different item.
    Path('test_handler_choice_logic.py').write_text(source, encoding='utf-8')
    test_source = Path('tools/customer_handler/test.py').read_text(encoding='utf-8')
    Path('test_handler_choice_test.py').write_text(test_source, encoding='utf-8')
    return {'prepared': True}
