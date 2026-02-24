import re

RE_STR_LITERAL = re.compile(r'''
    ^[ \t]*
    (?P<lit>
        '
        (?:
            \\n        |
            \\t        |
            \\\\       |
            \\'        |
            [^\\\n\t']
        )*
        '
    |
        "
        (?:
            \\n        |
            \\t        |
            \\\\       |
            \\"        |
            [^\\\n\t"]
        )*
        "
    )
''', re.VERBOSE)

def f_repr_str_literal(m: re.Match[str]) -> str:
    return m.group('lit')
