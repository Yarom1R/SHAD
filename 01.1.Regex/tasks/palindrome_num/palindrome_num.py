import re

RE_PALINDROME_NUM = re.compile(r'''
    (?<!\S)
    (?:
        (?P<a5>[0-9])(?P=a5)(?P=a5)(?P=a5)(?P=a5)
      | (?P<b1>[0-9])(?P<b2>[0-9])(?P<b3>[0-9])(?P=b2)(?P=b1)
      | (?P<c1>[0-9])(?P<c2>[0-9])(?P=c2)(?P=c1)
      | (?P<d1>[0-9])(?P<d2>[0-9])(?P=d1)
      | (?P<e1>[0-9])(?P=e1)
      | [0-9]
    )
    (?!\S)
''', re.VERBOSE)
