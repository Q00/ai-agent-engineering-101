"""SOURCE_HASH_MANIFEST.json: 모든 TASK 소유 소스/증거 파일 sha256 (manifest 자신, RESULT/CHECK_ONLY 제외)."""
import hashlib, json
from pathlib import Path
T = Path(__file__).resolve().parents[1]
SKIP = {'SOURCE_HASH_MANIFEST.json', 'RESULT.json', 'CHECK_ONLY_RECEIPT.json', 'CHECKPOINT.json', 'author.stream.jsonl',
        'author.stderr.log', 'AUTHOR_EXIT.json'}
files = {}
for p in sorted(T.rglob('*')):
    r = p.relative_to(T).as_posix()
    if p.is_file() and '__pycache__' not in r and not r.startswith('tmp/') and p.name not in SKIP:
        files[r] = hashlib.sha256(p.read_bytes()).hexdigest()
man = {'schema': 'single-quote-source-manifest-v1', 'files': files, 'accepted_executor_logic_sha256': [],
       'note': '공식 forge 실행기 v1/v2 모두 의미 검증 실패 -> 승인 실행기 해시 없음(빈 목록). 부모 독립 검증 전 수용 아님.'}
(T / 'SOURCE_HASH_MANIFEST.json').write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding='utf-8')
print(len(files))
