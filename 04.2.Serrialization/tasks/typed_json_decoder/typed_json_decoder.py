import typing as tp
import json

from decimal import Decimal

def decode_typed_json(json_value: str) -> tp.Any:
    """
    Returns deserialized object from json string.
    Checks __custom_key_type__ in object's keys to choose appropriate type.

    :param json_value: serialized object in json format
    :return: deserialized object
    """

    def custom_object_hook(dct: tp.Dict[str, tp.Any]) -> tp.Dict[tp.Any, tp.Any]:
        if "__custom_key_type__" not in dct:
            return dct

        type_name = dct.pop("__custom_key_type__")

        type_map = {
            "int": int,
            "float": float,
            "decimal": Decimal
        }

        target_type = type_map.get(type_name)

        if target_type is None:
            return dct

        return {target_type(k): v for k, v in dct.items()}

    return json.loads(json_value, object_hook=custom_object_hook)
