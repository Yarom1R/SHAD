import typing as tp

def convert_to_common_type(values: list[tp.Any]) -> list[tp.Any]:
    """
    Takes list of multiple types' elements and convert each element to common type according to given rules
    :param values: list of multiple types' elements
    :return: list with elements converted to common type
    """

    if all(v is None or v == "" for v in values):
        return ["" if v is None or v == "" else str(v) for v in values]
    
    if any(isinstance(v, (list, tuple)) for v in values):
        result = []
        for v in values:
            if v is None or v == "":
                result.append([])
            elif isinstance(v, (list, tuple)):
                result.append(list(v))
            else:
                result.append([v])
        return result
    
    if any(isinstance(v, str) and v != "" for v in values):
        return ["" if v is None or v == "" else str(v) for v in values]
    
    non_empty = [v for v in values if v not in (None, "")]
    has_bool = any(isinstance(v, bool) for v in non_empty)
    all_bool_compatible = all(
        isinstance(v, (bool, int)) and (v in (0, 1) if isinstance(v, int) else True)
        for v in non_empty
    )
    if has_bool and all_bool_compatible:
        return [False if v is None or v == "" else bool(v) for v in values]
    
    if any(isinstance(v, (int, float)) for v in non_empty):
        has_float = any(isinstance(v, float) for v in non_empty)
        if has_float:
            return [0.0 if v is None or v == "" else float(v) for v in values]
        else:
            return [0 if v is None or v == "" else int(v) for v in values]
    
    return ["" if v is None or v == "" else str(v) for v in values]