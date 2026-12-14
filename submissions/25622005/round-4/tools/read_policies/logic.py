import json, os

def _read_json(path):
    if not os.path.exists(path):
        return {'exists': False, 'length': 0, 'content': None}
    with open(path, 'r', encoding='utf-8') as f:
        raw = f.read()
    try:
        data = json.loads(raw)
    except Exception:
        data = raw
    return {'exists': True, 'length': len(raw), 'content': data}

def run(args, kit):
    res = {
        'owner_policy': _read_json('owner_policy.json'),
        'agent_policy': _read_json('agent_policy.json'),
    }
    n = int(args.get('talk_lines') or 0)
    if n > 0:
        path = os.path.join('logs', 'talk.jsonl')
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                lines = f.readlines()[-n:]
            parsed = []
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                try:
                    parsed.append(json.loads(line))
                except Exception:
                    parsed.append(line)
            res['talk_tail'] = parsed
        else:
            res['talk_tail'] = []
    return res
