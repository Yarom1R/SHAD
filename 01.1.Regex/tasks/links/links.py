import re

RE_A_HREF = re.compile(r'''
    <[aA]
    (?=
        [^>]*\bhref\s*=\s*(?:
            "[^"]+"
          | [^\s"<>]+
        )
    )
    (?:
        [^">]
      | "(?:[^"]*)"
    )*
    \s*>
''', re.VERBOSE)

_RE_HREF_IN_TAG = re.compile(r'''
    href \s* = \s* (
        "([^"]+)"
      | ([^\s"<>]*?) (?=(?:\s*/>|[\s>]))
    )
''', re.IGNORECASE | re.VERBOSE)

def f_link(m: re.Match[str]) -> str:
    tag = m.group(0)
    last = None
    for whole, quoted, unquoted in _RE_HREF_IN_TAG.findall(tag):
        if quoted:
            last = quoted
        else:
            last = unquoted
    return last if last is not None else ''
