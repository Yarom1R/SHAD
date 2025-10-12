def normalize_path(path: str) -> str:
    """
    :param path: unix path to normalize
    :return: normalized path
    """
    if not path:
        return '.'

    is_absolute = path.startswith('/')
    parts = path.split('/')
    stack = []

    for part in parts:
        if part == '' or part == '.':
            continue
        elif part == '..':
            if stack and stack[-1] != '..':
                stack.pop()
            elif not is_absolute:
                stack.append(part)
        else:
            stack.append(part)

    result = '/'.join(stack)

    if is_absolute:
        result = '/' + result
        while result.startswith('/..'):
            if len(result) == 3:
                return '/'
            elif result[3] == '/':
                result = '/' + result[4:]
            else:
                result = '/'

    return result if result else '.'
