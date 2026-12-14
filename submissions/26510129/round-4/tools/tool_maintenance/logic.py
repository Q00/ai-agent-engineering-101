import json, time

def run(args, kit):
    try:
        with open('harness/out/tool_audit.json', encoding='utf-8') as f:
            audit = json.load(f)
    except FileNotFoundError:
        audit = {}
    tickets = audit.get('tickets', [])
    if not isinstance(tickets, list):
        return {'error': 'invalid tickets'}
    action = args.get('action')
    if action == 'list':
        done = set()
        try:
            with open('tool_lifecycle.jsonl', encoding='utf-8') as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        if 'ticket' in row:
                            done.add(row['ticket'])
                    except (ValueError, TypeError):
                        continue
        except FileNotFoundError:
            pass
        pending = [t for t in tickets if isinstance(t, dict) and t.get('id') not in done]
        return {'tickets': pending[:3], 'open': len(pending), 'generated_at': audit.get('generated_at')}
    if action == 'record':
        decision = args.get('decision')
        if decision not in ('retired', 'kept', 'repaired', 'waiting', 'failed'):
            return {'error': 'invalid decision'}
        ticket = args.get('ticket')
        found = next ( (t for t in tickets if isinstance(t, dict) and t.get('id') == ticket), None)
        if found is None:
            return {'error': 'ticket not found'}
        row = {'ts': int(time.time()), 'ticket': ticket, 'tool': found.get('tool'), 'decision': decision, 'note': str(args.get('note', ''))[:300]}
        if not kit.testing:
            with open('tool_lifecycle.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
        return row
    return {'error': 'invalid action'}
