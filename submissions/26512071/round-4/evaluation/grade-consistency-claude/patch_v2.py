from pathlib import Path
p = Path('customer_desk.py'); s = p.read_text(encoding='utf-8'); L = s.split('\n')
def between(a, b):
    i = next(k for k, l in enumerate(L) if l.startswith(a)); j = next(k for k in range(i + 1, len(L)) if L[k].startswith(b)); return i, j
# 1) regex block
i = next(k for k, l in enumerate(L) if l.startswith('# Any standalone capital'))
L[i:i + 3] = [
"# Grade-bearing prose (bounded, stated coverage): a standalone A/B/C after NFKC, the words 등급/grade(s)",
"# in any case, '<letter>급', and 특급/최상급/상급/중급/하급. A sentence with any of these is never forwarded;",
"# grade facts the customer sees are rendered by code from fresh offers only.",
"GRADE_LETTER = re.compile(r'(?<![A-Za-z0-9])([ABC])(?![A-Za-z0-9])|(?i:grades?)\s*[:=]?\s*([abcABC])(?![A-Za-z0-9])')",
"GRADE_PROSE = re.compile(r'(?<![A-Za-z0-9])[ABC](?![A-Za-z0-9])|(?i:\bgrades?\b)|등급|[A-Ca-c]\s*급|특급|최상급|상급|중급|하급')",
"SENTENCE = re.compile(r'[^.!?。\n]+[.!?。]*')"]
s = '\n'.join(L); L = s.split('\n')
# 2) replace grade_mentions + grade_check with projection
i, j = between('def grade_mentions', 'def jwt_payload')
L[i:j] = '''def project(reply, offers, target=None, refs=None, unavailable=None):
    """Deterministic grade projection. Returns (text, facts, dropped_letters, dropped). Every sentence of
    the AI reply that bears a grade is withheld, true or not; refs / unavailable_grades only SELECT which
    code-verified facts are rendered: a fact line per referenced unit from fresh offers, and an absence
    line only for a requested grade really absent from offers. Non-grade sentences pass unchanged."""
    by_unit = {o['unit']: o for o in offers}
    kept, dropped, letters = [], 0, set()
    for sent in SENTENCE.findall(unicodedata.normalize('NFKC', reply)) or ([reply] if reply.strip() else []):
        if GRADE_PROSE.search(sent):
            dropped += 1
            letters |= {(a or b).upper() for a, b in GRADE_LETTER.findall(sent)} or {'?'}
        elif sent.strip():
            kept.append(sent.strip())
    units = [by_unit[u] for u in dict.fromkeys(refs if isinstance(refs, list) else [])
             if isinstance(u, str) and u in by_unit and (target is None or u != target['unit'])]
    if dropped and target is None and not units:
        units = list(offers)
    facts = [terms_line(o) + ('' if o['checkout_available'] else f" ({o['note']})") for o in units]
    stocked = {o['grade'] for o in offers}
    facts += [f'[확인된 사실] 현재 {g}등급 재고는 없습니다.' for g in dict.fromkeys(unavailable if isinstance(unavailable, list) else [])
              if g in GRADES and g not in stocked]
    text = ' '.join(kept) if (kept or not reply.strip()) else '등급은 아래 확인된 재고 정보로 안내드립니다.'
    if dropped and not kept:
        text = '등급은 아래 확인된 재고 정보로 안내드립니다.'
    return text, facts, letters, dropped

'''.split('\n')
s = '\n'.join(L)
def rep(a, b):
    global s
    assert s.count(a) == 1, a[:70]; s = s.replace(a, b)
# 3) handle: projection instead of verdict branches
i0 = s.index("        target = by_unit.get(want) or by_unit.get(offer)\n")
i1 = s.index("        if want is not None:\n", i0)
s = s[:i0] + '''        target = by_unit.get(want) or by_unit.get(offer)
        reply, facts, said, dropped = project(reply, offers, target, out.get('refs'), out.get('unavailable_grades'))
        if dropped:
            data['grade_projection'] = {'withheld_sentences': dropped}
            self.log(trace + f' -> grade_prose_withheld {dropped}')
        if facts:
            reply = reply + '\n' + '\n'.join(facts)
        if want is not None and target is not None and dropped and not said <= {target['grade']}:
            self.log(trace + ' -> grade_unverified_no_checkout')
            return {'reply': reply + '\n' + terms_line(target) + '\n이 조건으로 구매하실지 확인해 주세요.',
                    'data': dict(data, offer=terms(target)), 'state': 'input_required'}
''' + s[i1:]
rep("            res = self.checkout(o, args)\n", "            prior = self.prior(args.get('task_id'))     # journal entry BEFORE this call: legacy proof\n            res = self.checkout(o, args)\n")
rep("            why = self.deliverable(jwt, o, args)", "            why = self.deliverable(jwt, o, args, prior)")
rep('''    def deliverable(self, jwt, o, args):''', '''    def prior(self, task):
        try:
            return copy.deepcopy(self.record(task)) if self.record else None
        except Exception:
            return None

    def deliverable(self, jwt, o, args, prior=None):''')
rep("        return verify_issued(jwt, o, record, fresh, self.clock())", "        return verify_issued(jwt, o, record, fresh, self.clock(), prior)")
rep("def verify_issued(jwt, o, record, fresh, now):", "def verify_issued(jwt, o, record, fresh, now, prior=None):")
rep('''    if 'private' in q and q['private'] is not True:     # absent only on journaled pre-sealing (public) issuances
        return 'privacy_mismatch\'''', '''    if q.get('private') is not True and not ('private' not in q and isinstance(prior, dict)
                                             and prior.get('jwt') == jwt and prior.get('payload') == q):
        return 'privacy_mismatch'      # missing private only for the byte-identical JWT journaled before this call''')
rep('''            st = json.loads((Path(root) / STATE_FILES[1]).read_text(encoding='utf-8'))
            return''', '''            f = Path(root) / STATE_FILES[1]
            if not f.exists():          # absent food journal = valid empty
                return None
            st = json.loads(f.read_text(encoding='utf-8'))
            return''')
rep("import base64\nimport json\n", "import base64\nimport copy\nimport json\n")
s = s.replace("names another grade. After signing", "names another grade. After signing")
p.write_text(s, encoding='utf-8')
