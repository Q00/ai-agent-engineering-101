"""Byte-exact anchor replacement that preserves each file's own line endings (CRLF / LF / mixed)."""
from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    b = p.read_bytes()
    for old, new in pairs:
        done = False
        for nl in (b'\r\n', b'\n'):
            o = old.encode('utf-8').replace(b'\n', nl)
            if b.count(o) == 1:
                b = b.replace(o, new.encode('utf-8').replace(b'\n', nl))
                done = True
                break
        if not done:
            raise SystemExit('anchor not unique/absent in %s: %r' % (p.name, old[:90]))
    p.write_bytes(b)
    print('patched', p.name, len(pairs))
