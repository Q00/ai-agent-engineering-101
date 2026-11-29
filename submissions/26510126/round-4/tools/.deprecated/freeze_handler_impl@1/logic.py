from pathlib import Path
import hashlib
def run(args,kit):
 p=Path('test_handler_choice_logic.py').read_bytes();Path('customer_handler_v91_impl.py').write_bytes(p);return {'sha256':hashlib.sha256(p).hexdigest()}
