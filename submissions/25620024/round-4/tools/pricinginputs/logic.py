import json


def load_json(path):
    with open(path, encoding='utf-8') as source:
        return json.load(source)


def read_inputs(load):
    result = {}
    for path in ('policy.json', 'data/prices.json'):
        try:
            document = load(path)
        except (OSError, ValueError) as error:
            result[path] = {'error': type(error).__name__}
            continue
        if not isinstance(document, dict):
            result[path] = {'error': 'expected_object'}
            continue
        summary = {'keys': sorted(document)}
        if path == 'policy.json':
            for key in ('version', 'price', 'refund', 'promise', 'needs_hq_approval'):
                summary[key] = document.get(key)
        else:
            skus = document.get('skus')
            summary['sample'] = next(iter(skus.items()), None) if isinstance(skus, dict) else None
            summary['generated_at'] = document.get('generated_at')
            summary['updated_at'] = document.get('updated_at')
        result[path] = summary
    return result


def run(args, kit):
    return read_inputs(load_json)
