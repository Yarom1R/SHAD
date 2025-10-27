import typing as tp

def traverse_dictionary_immutable(
        dct: tp.Mapping[str, tp.Any],
        prefix: str = "") -> list[tuple[str, int]]:
    """
    :param dct: dictionary of undefined depth with integers or other dicts as leaves with same properties
    :param prefix: prefix for key used for passing total path through recursion
    :return: list with pairs: (full key from root to leaf joined by ".", value)
    """
    result = []
    for key in dct.keys():
        if isinstance(dct[key], dict):
            if len(prefix) != 0:
                result += traverse_dictionary_immutable(dct[key], prefix + "." + str(key))
            else:
                result += traverse_dictionary_immutable(dct[key], str(key))
        else:
            if len(prefix) == 0:
                result.append(tuple([str(key), dct[key]]))
            else:
                result.append(tuple([prefix + "." + str(key), dct[key]]))

    return result

d = {
    "a": 1,
    "b": {
        "c": 2,
        "d": {
            "e": 5,
            "f": 6
        }
    }
}

print(traverse_dictionary_immutable(d))

def traverse_dictionary_mutable(
        dct: tp.Mapping[str, tp.Any],
        result: list[tuple[str, int]],
        prefix: str = "") -> None:
    """
    :param dct: dictionary of undefined depth with integers or other dicts as leaves with same properties
    :param result: list with pairs: (full key from root to leaf joined by ".", value)
    :param prefix: prefix for key used for passing total path through recursion
    :return: None
    """
    for key in dct.keys():
        if isinstance(dct[key], dict):
            if len(prefix) != 0:
                result += traverse_dictionary_immutable(dct[key], prefix + "." + str(key))
            else:
                result += traverse_dictionary_immutable(dct[key], str(key))
        else:
            if len(prefix) == 0:
                result.append(tuple([str(key), dct[key]]))
            else:
                result.append(tuple([prefix + "." + str(key), dct[key]]))

result = []
print(traverse_dictionary_mutable(d, result))
print(result)

def traverse_dictionary_iterative(
        dct: tp.Mapping[str, tp.Any]
        ) -> list[tuple[str, int]]:
    """
    :param dct: dictionary of undefined depth with integers or other dicts as leaves with same properties
    :return: list with pairs: (full key from root to leaf joined by ".", value)
    """
    result = []
    stack = []

    for key, value in dct.items():
        stack.append((key, value))

    while stack:
        current_key, current_value = stack.pop()
        if isinstance(current_value, dict):
            for nested_key, nested_value in current_value.items():
                full_key = f"{current_key}.{nested_key}"
                stack.append((full_key, nested_value))
        else:
            result.append((current_key, current_value))

    return result

