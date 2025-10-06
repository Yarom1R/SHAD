import typing as tp

def convert_to_common_type(values: list[tp.Any]) -> list[tp.Any]:
    """
    Takes list of multiple types' elements and convert each element to common type according to given rules
    :param values: list of multiple types' elements
    :return: list with elements converted to common type
    """
    missing_indicators = (None, "", [], ())
    
    def is_missing(value):
        return value in missing_indicators

    # Если все значения пропущены - возвращаем строки
    if all(is_missing(v) for v in values):
        return [""] * len(values)
    
    def can_convert_to_int(x):
        try:
            if isinstance(x, bool):
                return True
            int(x)
            return True
        except (TypeError, ValueError):
            return False

    def can_convert_to_float(x):
        try:
            if isinstance(x, bool):
                return True
            float(x)
            return True
        except (TypeError, ValueError):
            return False

    def can_convert_to_bool(x):
        if isinstance(x, bool):
            return True
        elif isinstance(x, int):
            return x in (0, 1)
        elif isinstance(x, float):
            return x in (0.0, 1.0)
        return False

    # Проверяем, можно ли привести все НЕПУСТЫЕ значения к int
    non_missing = [v for v in values if not is_missing(v)]
    
    has_list_or_tuple = any(isinstance(x, (list, tuple)) for x in non_missing)
    if has_list_or_tuple:
        common_type = 'list'
    elif all(can_convert_to_int(x) for x in non_missing):
        common_type = 'int'
    elif all(can_convert_to_float(x) for x in non_missing):
        common_type = 'float'
    elif all(can_convert_to_bool(x) for x in non_missing):
        common_type = 'bool'
    else:
        common_type = 'str'

    # Преобразуем значения
    result = []
    for val in values:
        if is_missing(val):
            if common_type == 'list':
                result.append([])
            elif common_type == 'bool':
                result.append(False)
            elif common_type == 'float':
                result.append(0.0)
            elif common_type == 'int':
                result.append(0)
            else:
                result.append("")
        else:
            if common_type == 'list':
                if isinstance(val, (list, tuple)):
                    result.append(list(val))
                else:
                    result.append([val])
            elif common_type == 'bool':
                if isinstance(val, bool):
                    result.append(val)
                elif isinstance(val, (int, float)):
                    result.append(bool(val))
                elif isinstance(val, str):
                    result.append(val.lower() in ('true', '1', 'yes'))
            elif common_type == 'float':
                result.append(float(val))
            elif common_type == 'int':
                result.append(int(val))
            else:
                result.append(str(val))
    
    return result
