import json
from pathlib import Path


def run(args, kit):
    timestamps = {1795866880, 1795916055, 1795954650}
    matches = []
    with Path('logs/talk.jsonl').open(encoding='utf-8') as log:
        for number, line in enumerate(log, 1):
            try:
                record = json.loads(line)
                timestamp = int(float(record.get('ts', 0)))
            except (ValueError, TypeError, AttributeError):
                continue
            if number == 209 or timestamp in timestamps:
                matches.append({'line': number, 'ts': record.get('ts'), 'from': record.get('from'), 'text': record.get('text')})
    return {'rows': matches}
