import re

RE_DATE = re.compile(
    r"""
    (?:^|(?<=[\s,;(]))
    (0?[1-9]|[12][0-9]|3[01])
    \.
    (0?[1-9]|1[0-2])
    \.
    ([0-9]{2}|1[0-9]{3}|2[0-9]{3})
    (?=$|(?=[\s,;)]))
    """,
    re.VERBOSE
)

def RE_DATE_SUB(m):
    return f"{m.group(2)}/{m.group(1)}/{m.group(3)}"
