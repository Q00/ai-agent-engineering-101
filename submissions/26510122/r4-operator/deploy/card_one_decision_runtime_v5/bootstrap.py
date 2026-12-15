"""HOST entry selection only; reuse the original cache reader binding and business checks."""
from pathlib import Path
from hashlib import sha256
import argparse,importlib.util,json,sys
HERE=Path(__file__).resolve().parent
OPERATOR=HERE.parent.parent
CACHE_MANIFEST_SHA="96258c12c8c0790167ed2ac49004972837d0f77159aab78865fefac7cba96786"
CACHE_BOOTSTRAP_SHA="20db91e85bffa311f0bbc4288e8f3b858030a1b5b59cf349bae51b66758b5eae"
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest-sha',required=True)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--reselect-once',action='store_true',
                        help='Run one authorized live classroom card reselection.')
    parser.add_argument('original_args',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    source=OPERATOR/'deploy/price_context_runtime_v11/price_context_bootstrap.py'
    raw=source.read_bytes()
    if sha256(raw).hexdigest()!=CACHE_BOOTSTRAP_SHA:raise ValueError('original filesystem binding changed')
    spec=importlib.util.spec_from_file_location('_cache_reader_binding_v10',source)
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module
    exec(compile(raw,str(source),'exec'),module.__dict__)
    manifest_raw=module.checked(HERE/'MANIFEST.json')
    if sha256(manifest_raw).hexdigest()!=args.manifest_sha:raise ValueError('card single-decision manifest changed')
    entries=json.loads(manifest_raw)['file_sha256']
    if 'bootstrap.py' not in entries or 'card_maintenance.py' not in entries:raise ValueError('missing pinned entry')
    for name,pin in entries.items():
        relative=Path(name)
        if relative.is_absolute() or '..' in relative.parts or sha256(module.checked(HERE/relative)).hexdigest()!=pin:raise ValueError('card single-decision dependency changed')
    base,helper=module.prepare('card',CACHE_MANIFEST_SHA)
    entry='card_class_reselection_host.py' if args.reselect_once else 'card_maintenance.py'
    base.TARGETS['card']=(HERE.name,entry,args.manifest_sha,'file_sha256')
    original=args.original_args
    if original[:1]==['--']:original=original[1:]
    if args.reselect_once:original=[*original,'--allow-live']
    result=base.run('card',original,check=args.check)
    if args.check:print(json.dumps({**result,'selection_model_budget':1,'source_only':True}))
if __name__=='__main__':main()
