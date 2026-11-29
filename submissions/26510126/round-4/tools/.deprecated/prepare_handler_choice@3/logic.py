from pathlib import Path


def run(args, kit):
    logic_path = Path('test_handler_choice_logic.py')
    test_path = Path('test_handler_choice_test.py')
    source = logic_path.read_text(encoding='utf-8')
    tests = test_path.read_text(encoding='utf-8')
    before = " asked=re.search(r'결제서.{0,30}(부탁|보내|발급|주세요|요청)',text)"
    after = " asked=re.search(r'결제서(?:를|도)?\\s*(?:알려\\s*주|부탁|보내|발급|주세|요청)',text)"
    if before not in source and after not in source:
        raise ValueError('checkout request pattern missing')
    source = source.replace(before, after, 1)
    old_label = "60:['Gfd644e44'],88:"
    new_label = "60:['Gfd644e44'],70:['G4896d826'],88:"
    if old_label not in tests and new_label not in tests:
        raise ValueError('replay label anchor missing')
    tests = tests.replace(old_label, new_label, 1)
    compile(source, str(logic_path), 'exec')
    compile(tests, str(test_path), 'exec')
    logic_path.write_text(source, encoding='utf-8')
    test_path.write_text(tests, encoding='utf-8')
    return {'ok': True}
