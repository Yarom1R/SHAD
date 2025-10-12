def normalize_path(path: str) -> str:
    """
    :param path: unix path to normalize
    :return: normalized path
    """
    if not path:
        return '.'

    parts = path.split('/')
    stack = []

    for part in parts:
        if part == '' or part == '.':
            continue
        elif part == '..':
            if stack and stack[-1] != '..':
                stack.pop()
            else:
                stack.append(part)
        else:
            stack.append(part)

    result = '/'.join(stack)

    if path.startswith('/'):
        if not result:
            return '/'
        if not result.startswith('/'):
            result = '/' + result
        if result.startswith('../'):
            result = '/' + result
    else:
        if not result:
            return '.'

    return result
