"""ROLLING_SALE round 53 (owner chat 2026-12-14 "원인 기록 추가").
Since 12-14 11:54 every model-desk call returns HTTP 503 and the runtime logs only 'model_desk_request_failed', because it
drops the market's error text. Fix: for an HTTP error that matched no known reason, append a sanitized short excerpt of
the market's own message as 'desk_said=...': whitespace collapsed, bearer/JWT/long token-like runs masked, URLs masked,
cut to 160 chars. Nothing else changes (no retry, no fallback, same exception type).
Preimage == live round-4/market_runtime.py 8a21dc7a7dc20482."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
R4 = HERE.parents[2]
n = 'market_runtime.py'
(HERE / 'preserved_r52').mkdir(exist_ok=True)
assert hashlib.sha256((R4 / n).read_bytes()).hexdigest().startswith('8a21dc7a7dc20482'), n
shutil.copyfile(R4 / n, HERE / 'preserved_r52' / n)
shutil.copyfile(R4 / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""                error_type = type(exc).__name__
                raise OSError(prefix+reason+'; error_type='+error_type+'; no provider fallback') from None
""", """                error_type = type(exc).__name__
                said = desk_said(text) if (status and reason == 'model_desk_request_failed') else ''   # r53
                raise OSError(prefix+reason+'; error_type='+error_type+'; no provider fallback'
                              + ('; desk_said=' + said if said else '')) from None
"""),
("""REJECTION_REASONS = (""", """def desk_said(text, limit=160):
    \"\"\"r53: the market's own error message from 'HTTP nnn: body', safe to log: no credentials, URLs or long tokens.\"\"\"
    try:
        body = re.sub(r'^HTTP \\d{3}:\\s*', '', str(text))
        try:
            j = json.loads(body)
            e = j.get('error') if isinstance(j, dict) else None
            body = (e.get('message') or json.dumps(e)) if isinstance(e, dict) else (e if isinstance(e, str) else body)
        except Exception:
            pass
        body = re.sub(r'(?i)bearer\\s+\\S+', 'bearer <masked>', body)
        body = re.sub(r'https?://\\S+', '<url>', body)
        body = re.sub(r'eyJ[\\w-]+\\.[\\w-]+\\.[\\w-]*', '<jwt>', body)
        body = re.sub(r'[A-Za-z0-9_\\-+/=]{32,}', '<masked>', body)
        body = re.sub(r'\\s+', ' ', body).strip()
        return body[:limit]
    except Exception:
        return ''


REJECTION_REASONS = ("""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
