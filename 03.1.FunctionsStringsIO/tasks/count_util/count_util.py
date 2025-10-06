def count_util(text: str, flags: str | None = None) -> dict[str, int]:
    """
    :param text: text to count entities
    :param flags: flags in command-like format - can be:
        * -m stands for counting characters
        * -l stands for counting lines
        * -L stands for getting length of the longest line
        * -w stands for counting words
    More than one flag can be passed at the same time, for example:
        * "-l -m"
        * "-lLw"
    Ommiting flags or passing empty string is equivalent to "-mlLw"
    :return: mapping from string keys to corresponding counter, where
    keys are selected according to the received flags:
        * "chars" - amount of characters
        * "lines" - amount of lines
        * "longest_line" - the longest line length
        * "words" - amount of words
    """
    chars = len(text)

    lines = text.count('\n')
    if text and not text.endswith('\n'):
        lines += 1

    lines_list = text.splitlines()
    longest_line = max(len(line) for line in lines_list) if lines_list else 0

    words = len(text.split())

    if flags is None:
        flags_set = {'l', 'm', 'L', 'w'}
    else:
        flags_set = set()
        for char in flags:
            if char in {'l', 'm', 'L', 'w'}:
                flags_set.add(char)

    result = {}
    if 'l' in flags_set:
        result['lines'] = lines
    if 'm' in flags_set:
        result['chars'] = chars
    if 'L' in flags_set:
        result['longest_line'] = longest_line
    if 'w' in flags_set:
        result['words'] = words

    return result
