"""stdin or one JSON file -> canonical JSON stdout; no state writes/network."""
import json
from pathlib import Path
import sys
from memory import canonical
from orchestrator import decide, failure


def main():
    try:
        text=Path(sys.argv[1]).read_text(encoding='utf-8') if len(sys.argv)==2 else sys.stdin.read()
        def unique(pairs):
            out={}
            for key,value in pairs:
                if key in out: raise ValueError('duplicate JSON key: '+key)
                out[key]=value
            return out
        def invalid(value):
            raise ValueError('nonfinite JSON number: '+value)
        request=json.loads(text,object_pairs_hook=unique,parse_constant=invalid)
        result=decide(request)
    except (ValueError,OSError) as exc:
        result=failure(str(exc))
    print(canonical(result))
    return 2 if result['status']=='FAIL_CLOSED' else 0


if __name__=='__main__':
    raise SystemExit(main())
