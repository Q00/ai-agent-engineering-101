"""Changing a live tool by edits instead of rewriting it. Pure functions: no model, no files.

Why: the a2a handler is about 500 lines. Until 2026-11-26 the toolsmith answered every change with the whole logic.py
and test.py again; at Opus' output speed that took 5-8 minutes (over the 300 s limit then: Opus and Sonnet both timed
out), and whatever the request did not mention could change by accident. With edits the answer is a few dozen lines:
each edit names a file, a piece of its current text that occurs exactly once, and the text to put in its place. The
gateway applies them in code and checks that both files still compile; the kit's sandbox test decides the rest.

    {"edits": [{"file": "logic.py" | "test.py", "old": "<exact current text, unique in the file>", "new": "<text>"},
               {"file": "test.py", "append": "<new test code added at the end>"}]}
"""

FILES = ("logic.py", "test.py")

EDIT_FORMAT = """This tool exists and is live; its current logic.py and test.py are below. Do NOT write the files again.
Answer with one JSON object and nothing else:
{"edits": [{"file": "logic.py" or "test.py", "old": "<a piece of that file's current text>", "new": "<what replaces it>"},
           {"file": "logic.py" or "test.py", "append": "<code added at the end of that file>"}],
 "description": "<the tool's description, only if it changes>",
 "permission": {<the whole permission object, only if it changes>}}
Rules for edits:
- "old" is copied EXACTLY from the current file (spaces, quotes, line breaks) and must occur exactly ONCE in it: take
  enough lines around the change to make it unique, but no more than needed. Whole lines only.
- Edits are applied in the order given, each to the result of the one before.
- To change a function, replace that function (its def line to its last line), not the whole file. New helpers go in
  with an edit next to where they are used, or with "append".
- Keep test.py true to the new behaviour: change the test cases the request invalidates, add the cases it asks for
  (new test functions are called from test(run, kit); edit test() to call them).
- Everything the request does not mention stays as it is."""

WHOLE_ALLOWED = """
If the request truly needs most of the file rewritten, answer instead with the whole files:
{"logic": "<logic.py>", "test": "<test.py>", "description": "...", "permission": {...}}"""

EDITS_ONLY = """
This file is long: answer with edits only, however many the request needs (a request with several numbered changes
is several edits, one or two per change). Do not send the whole files."""
BIG = 150            # lines of logic.py from which a whole rewrite is no longer offered (it takes 5 minutes and more)


def edit_format(logic):
    return EDIT_FORMAT + (EDITS_ONLY if len(logic.splitlines()) >= BIG else WHOLE_ALLOWED)


def apply_edits(files, edits):
    """files: {"logic.py": text, "test.py": text}. Returns (new files, problems). Nothing is applied when any edit
    has a problem: a half-applied change is worse than none."""
    out, problems = dict(files), []
    if not isinstance(edits, list) or not edits:
        return files, ["no edits given"]
    for i, e in enumerate(edits, 1):
        if not isinstance(e, dict) or e.get("file") not in FILES:
            problems.append(f"edit {i}: file must be logic.py or test.py")
            continue
        name = e["file"]
        if isinstance(e.get("append"), str) and e["append"].strip():
            out[name] = out[name].rstrip("\n") + "\n\n\n" + e["append"].strip("\n") + "\n"
            continue
        old, new = e.get("old"), e.get("new")
        if not isinstance(old, str) or not old.strip() or not isinstance(new, str):
            problems.append(f"edit {i} ({name}): needs \"old\" and \"new\" (or \"append\")")
            continue
        n = out[name].count(old)
        if n == 0 and out[name].count(old.strip("\n")) == 1:      # only the outer blank lines differ
            old, new, n = old.strip("\n"), new.strip("\n"), 1
        if n != 1:
            first = old.strip().splitlines()[0][:80] if old.strip() else ""
            problems.append(f"edit {i} ({name}): \"old\" occurs {n} times in the current file, it must occur exactly "
                            f"once (it starts with: {first!r})")
            continue
        out[name] = out[name].replace(old, new, 1)
    if problems:
        return files, problems
    return out, syntax_problems(out)


def syntax_problems(files):
    problems = []
    for name in FILES:
        try:
            compile(files.get(name) or "", name, "exec")
        except SyntaxError as e:
            line = (files.get(name) or "").splitlines()[e.lineno - 1].strip()[:100] if e.lineno else ""
            problems.append(f"{name} does not compile after the edits: {e.msg} at line {e.lineno}: {line!r}")
    if "def run" not in (files.get("logic.py") or ""):
        problems.append("logic.py no longer defines run(args, kit)")
    if "def test" not in (files.get("test.py") or ""):
        problems.append("test.py no longer defines test(run, kit)")
    return problems


def changed_lines(before, after):
    """How much of the tool the edits touched, for the log."""
    import difflib
    n = 0
    for name in FILES:
        for line in difflib.unified_diff((before.get(name) or "").splitlines(), (after.get(name) or "").splitlines(),
                                         lineterm="", n=0):
            if line[:1] in "+-" and line[:3] not in ("+++", "---"):
                n += 1
    return n
