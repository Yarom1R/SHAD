import re


RE_HEX_LITERAL = re.compile(
    r"""
    ^\s*
    (0[xX][0-9a-fA-F]+)
    (?=\s|$|[+\-*/])
    """,
    re.VERBOSE,
)


def f_repr_hex_literal(m: re.Match[str]) -> str:
    return m.group(1)
