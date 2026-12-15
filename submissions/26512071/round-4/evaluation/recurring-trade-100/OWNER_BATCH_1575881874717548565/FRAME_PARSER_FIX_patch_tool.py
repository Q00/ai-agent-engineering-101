"""One-shot source patch applied by the FRAME_PARSER_FIX child (kept as provenance artifact)."""
import sys
import pathlib

p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding='utf-8')
old_start = s.index('def reply_payload(text, nonce):')
old_end = s.index('def snapshot_rows(raw):')
new = r'''class FrameError(ValueError):
    pass


def _no_dup(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise FrameError('duplicate_key')
    return dict(pairs)


_DEC = json.JSONDecoder(object_pairs_hook=_no_dup)
_WS = ' \t\r\n'


def _ws(text, i):
    while i < len(text) and text[i] in _WS:
        i += 1
    return i


def _scan_object(text, i):
    """Lexical top-level field scan of the object starting at text[i] == '{'. Each key/value is a COMPLETE
    subdocument decoded by raw_decode (duplicate keys rejected at every nesting). Returns (fields, end, closed);
    the scan stops at the first position that is not a complete field (closed=False). Never appends/repairs."""
    fields, i, closed = [], _ws(text, i + 1), False
    if i < len(text) and text[i] == '}':
        return fields, i + 1, True
    while i < len(text) and text[i] == '"':
        try:
            key, j = _DEC.raw_decode(text, i)
        except FrameError:
            raise
        except ValueError:
            break
        j = _ws(text, j)
        if j >= len(text) or text[j] != ':':
            break
        vs = _ws(text, j + 1)
        try:
            val, ve = _DEC.raw_decode(text, vs)
        except FrameError:
            raise
        except ValueError:
            break
        if any(k == key for k, *_ in fields):
            raise FrameError('duplicate_key')
        fields.append((key, val, vs, ve))
        i = _ws(text, ve)
        if i < len(text) and text[i] == ',':
            i = _ws(text, i + 1)
            continue
        if i < len(text) and text[i] == '}':
            closed, i = True, i + 1
        break
    return fields, i, closed


def _benign_suffix(rest):
    """Transport noise only: nothing that could carry another field/object/action."""
    return not any(c in rest for c in '{[:,')


def parse_frame(text, nonce):
    """Stateless strict reply-frame parser (no repair, no regex action extraction).
    kind: 'bare' (no action frame; bare decision/query JSON validated downstream), 'reply' (payload = exact
    args.data JSON substring, or the original decoded JSON-string data), 'reject' (error set)."""
    text = text if isinstance(text, str) else ''
    out = {'kind': 'reject', 'payload': None, 'error': None, 'partial_subdocument_used': False,
           'original_sha256': sha256(text), 'data_sha256': None}

    def rej(e):
        out['error'] = e
        return out
    start = text.find('{')
    if start < 0:
        out.update(kind='bare', payload=text)
        return out
    try:
        fields, end, closed = _scan_object(text, start)
    except FrameError as e:
        return rej('frame_' + str(e))
    names = [k for k, *_ in fields]
    if 'action' not in names:
        if 'args' in names or (not closed and '"action"' in text):
            return rej('frame_action_missing')
        out.update(kind='bare', payload=text)
        return out
    if not _benign_suffix(text[end:]):
        return rej('frame_suffix_structural')
    out['partial_subdocument_used'] = not closed
    f = {k: (v, vs, ve) for k, v, vs, ve in fields}
    if f['action'][0] != 'reply':
        return rej('frame_action_not_reply')
    if 'args' not in f or not isinstance(f['args'][0], dict):
        return rej('frame_args_incomplete')
    afields, aend, aclosed = _scan_object(text, f['args'][1])
    if not aclosed or aend != f['args'][2]:
        return rej('frame_args_incomplete')
    a = {k: (v, vs, ve) for k, v, vs, ve in afields}
    if 'to' not in a or a['to'][0] != nonce:
        return rej('frame_nonce_mismatch')
    if 'data' in a:
        data, ds, de = a['data']
        if isinstance(data, dict):
            payload, obj = text[ds:de], data
        elif isinstance(data, str):
            try:
                obj = _DEC.decode(data)
            except FrameError as e:
                return rej('frame_data_' + str(e))
            except ValueError:
                return rej('frame_data_string_invalid_json')
            if not isinstance(obj, dict):
                return rej('frame_data_not_object')
            payload = data
        else:
            return rej('frame_data_type')
        if out['partial_subdocument_used'] and obj.get('server_nonce') != nonce:
            return rej('frame_data_nonce_mismatch')
    elif 'text' in a and isinstance(a['text'][0], str) and closed:
        payload = a['text'][0]
    else:
        return rej('frame_data_missing')
    out.update(kind='reply', payload=payload, data_sha256=sha256(payload))
    return out


def frame_provenance(fr):
    return {'original_sha256': fr['original_sha256'], 'data_sha256': fr['data_sha256'],
            'partial_subdocument_used': fr['partial_subdocument_used'], 'kind': fr['kind'], 'error': fr['error']}


def reply_payload(text, nonce):
    """Parse only. Support the system-required reply move, never invoke Mind.reply or any action callback."""
    fr = parse_frame(text, nonce)
    return fr['payload'] if fr['kind'] != 'reject' else ''


'''
s = s[:old_start] + new + s[old_end:]


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


rep("""def parse_queries(text, nonce):
    text = reply_payload(text, nonce)
    try:""", """def parse_queries(text, nonce):
    fr = parse_frame(text, nonce)
    if fr['kind'] == 'reject':
        return None, fr['error']
    text = fr['payload']
    try:""")
rep("""                trail.update(stage1_text=t1, stage1_sha256=sha256(t1), queries=queries, query_error=qerr,""",
    """                trail.update(stage1_text=t1, stage1_sha256=sha256(t1),
                             stage1_frame=frame_provenance(parse_frame(t1, nonce)), queries=queries, query_error=qerr,""")
rep("""            model_text = text
            text = reply_payload(model_text, nonce)
""", """            model_text = text
            fr2 = parse_frame(model_text, nonce)
            text = fr2['payload'] if fr2['kind'] != 'reject' else ''
            trail['stage2_frame'] = frame_provenance(fr2)
""")
rep("""            return 200, {'ok': True, 'nonce': nonce, 'capture_sha256': sha256(canon(cap)),""",
    """            problem = parse_problem(text)
            qerr = trail.get('query_error')
            available = bool(qerr is None and trail.get('candidate_skus') and fr2['kind'] != 'reject'
                             and problem is None)
            return 200, {'ok': True, 'nonce': nonce, 'capture_sha256': sha256(canon(cap)),
                         'decision_available': available, 'query_error': qerr,
                         'stage2_frame_error': fr2['error'],""")
rep("""                         'decision_parse_problem': parse_problem(text)}""",
    """                         'decision_parse_problem': problem}""")
p.write_text(s, encoding='utf-8')
print('patched')
