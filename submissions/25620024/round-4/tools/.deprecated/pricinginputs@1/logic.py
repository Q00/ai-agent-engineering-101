import json


def read_inputs(load):
    result = {}
    for path in ('policy.json', 'data/prices.json'):
        try:
            document = load(path)
            if not isinstance(document, dict):
                result[path] = {'error': 'expected_object'}
                continue
            if path == 'policy.json':
                result[path] = {'keys': sorted(document), 'version': document.get('version'), 'price': document.get('price')}
            else:
                skus = document.get('skus')
                sample = next(iter(skus.items()), None) if isinstance(skus, dict) else None
                result[path] = {'keys': sorted(document), 'generated_at': document.get('generated_at'), 'sample': sample}
        except (OSError, ValueError) as error:
            result[path] = {'error': type(error).__name__}
    return result


def load_json(path):
    with open(path, encoding='utf-8') as source:
        return json.load(source)


def run(args, kit):
    return read_inputs(load_json)
