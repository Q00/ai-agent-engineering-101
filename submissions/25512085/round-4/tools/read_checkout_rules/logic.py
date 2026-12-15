import re
import httpx

URL = 'https://market.ourolabs.ai/ROUND4.md'
TERMS = re.compile(r'checkout_jwt|\biat\b|expir|validity|/api/(orders|ledger|settle)|open order|supersed', re.I)
FIXTURE = '# Rules\n\nA checkout_jwt includes iat.\n\nOther material.\n\nGET /api/ledger returns settlement evidence.'

def run(args, kit):
    if kit.testing:
        document = FIXTURE
    else:
        response = httpx.get(URL, timeout=12, follow_redirects=False)
        response.raise_for_status()
        document = response.text
    matches = []
    heading = ''
    for block in re.split(r'\n\s*\n', document):
        first = block.lstrip().split('\n', 1)[0]
        if first.startswith('#'):
            heading = first
        if TERMS.search(block):
            matches.append({'section': heading, 'text': block.strip()})
    return {'source': URL, 'matches': matches}
