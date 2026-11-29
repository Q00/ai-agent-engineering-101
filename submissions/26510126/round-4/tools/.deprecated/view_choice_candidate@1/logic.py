from pathlib import Path
def run(args,kit):return {'logic':Path('test_handler_choice_logic.py').read_text(),'test':Path('test_handler_choice_test.py').read_text()}
