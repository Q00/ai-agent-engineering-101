import tokenize, io, keyword, sys
FS, FE = getattr(tokenize, 'FSTRING_START', -1), getattr(tokenize, 'FSTRING_END', -2)
def compact(src):
    lines = src.splitlines(keepends=True)
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    res, line, prev, depth, fs_start = [], '', None, 0, None
    for t in toks:
        if depth:
            if t.type == FS:
                depth += 1
            elif t.type == FE:
                depth -= 1
                if depth == 0:
                    (r0, c0), (r1, c1) = fs_start, t.end
                    assert r0 == r1
                    s = lines[r0 - 1][c0:c1]
                    need = prev is not None and (prev.string[-1:].isalnum() or prev.string[-1:] in '_"\')]}') and s[:1].isalnum()
                    line += (' ' if need else '') + s
                    prev = tokenize.TokenInfo(tokenize.STRING, s, fs_start, t.end, '')
            continue
        if t.type in (tokenize.NEWLINE, tokenize.NL):
            if line.strip():
                res.append(line.rstrip() + '\n')
            line, prev = '', None
            continue
        if t.type in (tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER, tokenize.COMMENT):
            continue
        if line == '':
            line = ' ' * t.start[1]
        if t.type == FS:
            depth, fs_start = 1, t.start
            continue
        s = t.string
        need = False
        if prev is not None:
            a = prev.string[-1:]
            b = s[:1]
            if (a.isalnum() or a in '_"\')]}') and (b.isalnum() or b in '_"\''):
                need = prev.type != tokenize.OP or a in ')]}'
                if prev.type == tokenize.OP and a in ')]}' and t.type == tokenize.OP:
                    need = False
                if prev.type in (tokenize.NAME, tokenize.NUMBER, tokenize.STRING) and t.type in (tokenize.NAME, tokenize.NUMBER, tokenize.STRING):
                    need = True
                if prev.type == tokenize.OP and a in ')]}' and not keyword.iskeyword(s) and t.type != tokenize.OP:
                    need = t.type in (tokenize.NAME, tokenize.NUMBER, tokenize.STRING) and keyword.iskeyword(s)
            if keyword.iskeyword(prev.string) and t.type == tokenize.OP and s in '([{-' and prev.string not in ('True', 'False', 'None'):
                need = True
            if keyword.iskeyword(s) and prev.type == tokenize.OP and prev.string in ')]}':
                need = True
        line += (' ' if need else '') + s
        prev = t
    return ''.join(res)
if __name__ == '__main__':
    src = open(sys.argv[1], encoding='utf-8').read()
    out = compact(src); compile(out, 'x', 'exec')
    import ast
    assert ast.dump(ast.parse(src)) == ast.dump(ast.parse(out)), 'AST changed'
    open(sys.argv[2], 'w', encoding='utf-8', newline='\n').write(out)
    print(len(src), '->', len(out))
