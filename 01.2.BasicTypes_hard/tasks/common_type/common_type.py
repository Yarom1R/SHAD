def get_common_type(type1: type, type2: type) -> type:
    """
    Calculate common type according to rule, that it must have the most adequate interpretation after conversion.
    Look in tests for adequacy calibration.
    :param type1: one of [bool, int, float, complex, list, range, tuple, str] types
    :param type2: one of [bool, int, float, complex, list, range, tuple, str] types
    :return: the most concrete common type, which can be used to convert both input values
    """
    numbers = {
        bool : 0,
        int : 1,
        float : 2,
        complex : 3
    }
    lists = {
        range : 0,
        tuple : 1,
        list : 2
    }
    
    if (type1 in numbers) and (type2 in numbers):
        if numbers[type1] > numbers[type2]:
            return type1
        return type2
    if (type1 in lists) and (type2 in lists):
        if lists[type1] > lists[type2]:
            return type1
        return type2
    return str

for type1 in [bool, int, float, complex, list, range, tuple, str]:
    for type2 in [bool, int, float, complex, list, range, tuple, str]:
        print(get_common_type(type1, type2))