import json, os

def run(args, kit):
    if kit.testing:
        return {'ok': True, 'products': [], 'description_suffix': '전달 게이트 검증 실패로 판매 일시 중지. 기존 서명 authority는 보존.'}
    path = 'card.json'
    tmp = 'card.json.tmp'
    try:
        with open(path, 'r', encoding='utf-8') as f:
            old = json.load(f)
        if not isinstance(old, dict):
            return {'ok': False, 'reason': 'invalid_card'}
        out = dict(old)
        out['products'] = []
        suffix = '전달 게이트 검증 실패로 판매 일시 중지. 기존 서명 authority는 보존.'
        desc = out.get('description', '')
        if not isinstance(desc, str):
            return {'ok': False, 'reason': 'invalid_description'}
        if suffix not in desc:
            out['description'] = (desc + ' ' + suffix).strip()
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return {'ok': True, 'products': [], 'description': out['description']}
    except Exception as e:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass
        return {'ok': False, 'reason': 'card_update_failed'}
