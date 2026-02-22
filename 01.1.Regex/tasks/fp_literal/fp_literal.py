import re
from dataclasses import dataclass


@dataclass
class FPLiteral:
    integral: str
    fractional: str
    exp: str | None


RE_FP_LITERAL = re.compile(
    r"""
    ^\s*
    (?:
        (?P<int>\d+)\.(?P<frac>\d*)
        |
        \.(?P<frac_only>\d+)
    )
    (?:
        [eE](?P<exp>[+-]?\d+)
    )?
    (?=\s|$|[+\-*/])
    """,
    re.VERBOSE,
)


def f_repr_fp_literal(m: re.Match[str]) -> FPLiteral:
    integral = m.group("int") or ""
    fractional = (
        m.group("frac")
        if m.group("int") is not None
        else m.group("frac_only")
    )
    exp = m.group("exp")

    return FPLiteral(
        integral=integral,
        fractional=fractional,
        exp=exp,
    )
