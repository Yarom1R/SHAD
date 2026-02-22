import re


RE_INT_LITERAL = re.compile(
    r"""
    ^\s*
    (
        0[xX][0-9a-fA-F]+
        |
        \d+
    )
    (?=\s|$|[+\-*/])
    """,
    re.VERBOSE,
)


def f_repr_int_literal(m: re.Match[str]) -> str:
    return m.group(1)
