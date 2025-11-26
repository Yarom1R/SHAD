from collections import OrderedDict
from collections.abc import Callable
from typing import Any, TypeVar
import functools

Function = TypeVar('Function', bound=Callable[..., Any])


def cache(max_size: int) -> Callable[[Function], Function]:
    """
    Returns decorator, which stores result of function
    for `max_size` most recent function arguments.
    :param max_size: max amount of unique arguments to store values for
    :return: decorator, which wraps any function passed
    """
    def decorator(func: Function) -> Function:
        lru = OrderedDict()

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            key = (args, frozenset(kwargs.items()))

            if key in lru:
                lru.move_to_end(key)
                return lru[key]

            result = func(*args, **kwargs)

            if len(lru) >= max_size:
                lru.popitem(last=False)

            lru[key] = result
            return result

        return wrapper  # type: ignore

    return decorator
