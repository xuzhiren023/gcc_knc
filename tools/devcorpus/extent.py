"""Source loop extents (C, C++, Fortran): the innermost loop whose header-to-end range holds a line (S16-292)."""
import re
from functools import lru_cache


def _strip(text):
    """Blank comments, string and character literals and preprocessor lines, keeping newlines."""
    pattern = r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|(?m:^[ \t]*#(?:/\*[\s\S]*?\*/|[^\n\\]|\\[\s\S])*)'
    return re.sub(pattern, lambda m: re.sub(r'[^\n]', ' ', m[0]), text, flags=re.S)


def _c_loops(text):
    s = _strip(text)
    n = len(s)
    line = lambda p: s.count('\n', 0, p) + 1

    def ws(p):
        while p < n and s[p].isspace():
            p += 1
        return p

    def close(p, o, c):
        depth = 0
        while p < n:
            depth += (s[p] == o) - (s[p] == c)
            p += 1
            if depth == 0 and s[p - 1] == c:
                return p
        return n

    def word(p):
        m = re.match(r'[A-Za-z_]\w*', s[p:p + 40])
        return m[0] if m else None

    def stmt(p, d=0):
        p = ws(p)
        if p >= n or d > 150:
            return n
        if s[p] == '{':
            return close(p, '{', '}')
        w = word(p)
        if w in ('for', 'while', 'switch', 'if'):
            e = stmt(close(ws(p + len(w)), '(', ')'), d + 1)
            r = ws(e)
            return stmt(r + 4, d + 1) if w == 'if' and word(r) == 'else' else e
        if w == 'do':
            e = stmt(p + 2, d + 1)
            r = ws(e)
            return ws(close(ws(r + 5), '(', ')')) + 1 if word(r) == 'while' else e
        depth = 0
        while p < n:
            depth += (s[p] in '({[') - (s[p] in ')}]')
            if s[p] == ';' and depth <= 0:
                return p + 1
            p += 1
        return n

    out = []
    for m in re.finditer(r'\b(for|while|do)\b', s):
        p, w = m.start(), m[1]
        if w == 'do':
            e = stmt(p + 2)
            r = ws(e)
            e = close(ws(r + 5), '(', ')') if word(r) == 'while' else e
        else:
            q = close(ws(p + len(w)), '(', ')')
            if w == 'while' and s[ws(q):ws(q) + 1] == ';':
                continue  # tail of a do-while
            e = stmt(q)
        out.append((line(p), line(max(e - 1, p))))
    return out


def _f_loops(text):
    out, stack = [], []
    for i, raw in enumerate(text.splitlines(), 1):
        x = re.sub(r'!.*', '', raw).strip().lower()
        m = re.match(r'^(?:\d+\s+)?(?:\w+\s*:\s*)?do\b(?:\s+(\d+)\b)?', x)
        if m and not re.match(r'^do\s*=', x):
            stack.append((i, m[1]))
        elif re.match(r'^(?:\d+\s+)?end\s*do\b', x) and stack:
            out.append((stack.pop()[0], i))
        else:
            label = re.match(r'^(\d+)\s', x)
            while label and stack and stack[-1][1] == label[1]:
                out.append((stack.pop()[0], i))
    return out


@lru_cache(maxsize=None)
def loops_of(path):
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return None
    return _f_loops(text) if path.lower().endswith(('.f90', '.f', '.f95', '.f03', '.for')) else _c_loops(text)


def innermost(path, line):
    """Header line of the innermost loop holding `line`; None if outside loops, False if the file is unreadable."""
    loops = loops_of(path)
    if loops is None:
        return False
    inside = [(b - a, a) for a, b in loops if a <= line <= b]
    return min(inside)[1] if inside else None


def span(path, line):
    """(header, end) of the innermost loop holding `line`, or None."""
    inside = [(b - a, a, b) for a, b in (loops_of(path) or []) if a <= line <= b]
    return min(inside)[1:] if inside else None


@lru_cache(maxsize=None)
def macro_lines(path):
    """Line numbers inside a backslash-continued preprocessor definition: loops there are not locatable by line."""
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return frozenset()
    out = set()
    for m in re.finditer(r'(?m:^[ \t]*#(?:/\*[\s\S]*?\*/|[^\n\\]|\\[\s\S])*)', text):
        if '\\' + chr(10) in m[0]:
            out.update(range(text.count(chr(10), 0, m.start()) + 1, text.count(chr(10), 0, m.end()) + 3))
    return frozenset(out)


def macro_use(path, line, indented=False):
    """True if `line` starts with a macro invocation (INSERT_GENTFUNC_BASIC( ... ) style): code generated there has the use line."""
    if indented and not path.lower().endswith(('.c', '.h', '.cc', '.cpp', '.cxx', '.hpp', '.hh', '.inl')):
        return False  # upper-case Fortran statements such as SS(N) = 0. look like macro uses
    try:
        text = open(path, encoding='utf-8', errors='replace').read().split(chr(10))
    except OSError:
        return False
    return 0 < line <= len(text) and re.match(r'[ \t]*[A-Z_][A-Z0-9_]*[ \t]*\(' if indented else r'[A-Z_][A-Z0-9_]*[ \t]*\(', text[line - 1]) is not None
