"""python3 -I ops/test_notes_pin.py: every '[운영자 최신 지시' line of notes.md stays in what the model reads, even when
the kit's own 3,000-char notes window (agent_kit.Mind.notes) has moved past it (11/26 21:40 check, 11/27 08:15).
Older '[운영자 지시 …]' lines are history and are not pinned (review I2)."""
import copy
import importlib.util
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent_kit_records as rec                             # noqa: E402

RACE = {'n': 0}


def fake_kit():
    class Mind:                                             # notes() is agent_kit.Mind.notes as in scripts/round4
        def __init__(self, root):
            self.root, self.pending = Path(root), {}

        def deliver(self, ev):
            self.pending[ev.id] = ev
            return ev

        def reply(self, args):
            return 'sent'

        def notes(self):
            try:
                out = (self.root / "notes.md").read_text(encoding="utf-8")[-3000:] or "(no notes yet)"
            except OSError:
                return "(no notes yet)"
            if RACE['n']:                                   # another writer appends right after the kit's read
                RACE['n'] -= 1
                with open(self.root / 'notes.md', 'a', encoding='utf-8') as f:
                    f.write('운영 교훈: 사이에 덧붙임.\n')
            return out

    class Toolbox:
        def call(self, name, args):
            return 'ok'

    return types.SimpleNamespace(Mind=Mind, Toolbox=Toolbox, mk=types.SimpleNamespace(LOG_MAX=1), log=lambda l='': None)


def real_kit_notes():
    """The real scripts/round4/agent_kit.py Mind.notes, when the kit imports here (market venv); else None."""
    p = HERE.parents[3] / 'scripts' / 'round4' / 'agent_kit.py'
    try:
        spec = importlib.util.spec_from_file_location('agent_kit_real', p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.Mind.notes
    except Exception as e:
        print('real kit not importable here (%s): fake only' % type(e).__name__)
        return None


A = '[운영자 최신 지시 11/26] 재고 0인 식품은 바로 품목당 2~4개 매입.'
B = '[운영자 최신 지시 11/26 19:5x 떨이] 곧 기한이 지나는 식품은 떨이로 판다.'
OLD = '[운영자 지시 11/25 03:40] 가격: 계란 20구 A 11,600 근처.'
C = '[운영자 최신 지시 11/27] 끝 쪽 지시.'


def check(ak, d, own):
    m = ak.Mind(d)
    (d / 'notes.md').unlink(missing_ok=True)
    assert m.notes() == '(no notes yet)', m.notes()
    (d / 'notes.md').write_text('', encoding='utf-8')
    assert m.notes() == own(m) == '(no notes yet)'

    short = '# 메모\n' + A + '\n운영 교훈: 짧다.\n'
    (d / 'notes.md').write_text(short, encoding='utf-8')
    assert m.notes() == own(m) == short[-3000:]

    text = '\n'.join(['# 메모', OLD, A, B, A, '운영 교훈: ' + '가' * 4000, C, '운영 교훈: 끝.']) + '\n'
    (d / 'notes.md').write_text(text, encoding='utf-8')
    out, tail = m.notes(), text[-3000:]
    assert out.endswith(tail), 'the kit tail comes last, unchanged'
    head = out[:-len(tail)]
    assert head.startswith(rec.PIN_HEAD)
    assert A in head and B in head and head.count(A) == 1 and head.index(A) < head.index(B), head
    assert OLD not in out, 'older operator lines are history, not pinned (I2)'
    assert C not in head and out.count(C) == 1, 'a line already in the tail is not repeated'
    assert '운영 교훈: 가' not in head

    w = copy.copy(m)                                        # a parallel worker's mind copy (install dispatch)
    assert w.notes() == out

    cut = '[운영자 최신 지시 11/26 반쪽] ' + '나' * 200
    text2 = '#\n' + '다' * 3000 + '\n' + cut + '\n' + '라' * (3000 - 100) + '\n'
    (d / 'notes.md').write_text(text2, encoding='utf-8')
    out2 = m.notes()
    assert cut in out2 and out2.endswith(text2[-3000:])

    (d / 'notes.md').write_bytes(b'\xff\xfe\x00bad')
    def outcome(f):
        try:
            return ('ok', f(m))
        except Exception as e:
            return ('raise', type(e))
    assert outcome(lambda x: x.notes()) == outcome(own), (outcome(lambda x: x.notes()), outcome(own))


def main():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        ak = fake_kit()
        own = ak.Mind.notes
        done = rec.install(ak, d / 'logs')
        assert 'Mind.notes(pinned)' in done, done
        check(ak, d, own)

        # a note appended between the kit's read and ours: read again, still pinned (M1)
        text = '\n'.join(['# 메모', A, '운영 교훈: ' + '가' * 4000]) + '\n'
        (d / 'notes.md').write_text(text, encoding='utf-8')
        RACE['n'] = 1
        out = ak.Mind(d).notes()
        assert A in out and out.startswith(rec.PIN_HEAD), out[:200]
        RACE['n'] = 0

        real = real_kit_notes()                             # the real kit's notes(), not the copy above (M2)
        if real:
            kit = fake_kit()
            kit.Mind.notes = real
            rec.install(kit, d / 'logs2')
            check(kit, d, real)
    # 12/05 08:22 tail protection: normal-length line split across -3000 boundary is recovered intact
    split_lesson = '공급 창 운영 교훈: refill qty는 해당 품목의 목표 총매입 수량이므로 처음부터 그 수량으로 견적한다.'
    rule_tag = '[고정 규칙 12/05] 정산 완료 전에는 설문을 붙이지 않는다.'
    filler = '\n'.join(f'기록 {i}: ' + '가' * 90 for i in range(40))
    tail_body = ('최근 기록 ' + '나' * 88 + '\n') * 30 + ('최근 끝 ' + '나' * 110 + '\n')
    text_split = '# 메모\n' + rule_tag + '\n' + filler + '\n' + split_lesson + '\n' + tail_body
    tail_s = text_split[-3000:]
    assert split_lesson not in tail_s and split_lesson[-15:] in tail_s, 'setup must split lesson'
    out_split = rec.pinned_notes(text_split, tail_s)
    assert out_split.endswith(tail_s), 'tail stays last and unchanged'
    assert split_lesson in out_split[:-len(tail_s)], 'split operational lesson recovered intact'
    assert rule_tag in out_split[:-len(tail_s)], 'durable [고정 규칙] tag pinned'
    # Legacy [운영자 지시 ...] line split across -3000 is still NOT recovered
    old_split = '[운영자 지시 11/25] 오래된 가격 안내 ' + '다' * 60
    text_old = '# 메모\n' + filler + '\n' + old_split + '\n' + tail_body
    tail_old = text_old[-3000:]
    assert old_split not in tail_old and old_split[-15:] in tail_old
    assert old_split not in rec.pinned_notes(text_old, tail_old)
    # Cap check + Neon A I3: break on first over-budget line so older shorter directives are never resurrected
    old_short = '[운영자 최신 지시 11/01] 구형 짧은 지시'
    mid_long = '[운영자 최신 지시 12/01] ' + '라' * (rec.PIN_MAX_CHARS - 100)
    newest_med = '[운영자 최신 지시 12/07] ' + '마' * 200
    chron = old_short + '\n' + mid_long + '\n' + newest_med + '\n' + '바' * 4000 + '\n'
    out_chron = rec.pinned_notes(chron, chron[-3000:])
    head_chron = out_chron[:-3000]
    assert newest_med in head_chron, 'newest directive kept'
    assert mid_long not in head_chron, 'over-budget mid directive dropped'
    assert old_short not in head_chron, 'Neon A I3: older shorter directive must NOT resurrect past dropped newer line'
    many_pins = '\n'.join(f'[운영자 최신 지시 12/{i:02d}] ' + '라' * 250 for i in range(1, 40))
    big = many_pins + '\n' + '마' * 4000 + '\n'
    out_big = rec.pinned_notes(big, big[-3000:])
    assert out_big.endswith(big[-3000:])
    assert len(out_big[:-3000]) <= rec.PIN_MAX_CHARS + len(rec.PIN_HEAD) + 10
    assert '[운영자 최신 지시 12/39]' in out_big[:-3000], 'newest pin preserved under cap'
    # Neon A M3: when cut lands right on '\n', the preceding line was NOT split and must not be pinned
    prev_line = '이전 일반 메모 줄은 잘리지 않음'
    exact_text = prev_line + '\n' + '사' * 2999
    exact_tail = exact_text[-3000:]
    assert exact_tail.startswith('\n')
    assert rec.pinned_notes(exact_text, exact_tail) == exact_tail
    print('test_notes_pin ok')


if __name__ == '__main__':
    main()
