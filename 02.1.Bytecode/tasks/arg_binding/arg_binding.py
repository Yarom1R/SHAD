from types import FunctionType
from typing import Any

CO_VARARGS = 4
CO_VARKEYWORDS = 8

ERR_TOO_MANY_POS_ARGS = 'Too many positional arguments'
ERR_TOO_MANY_KW_ARGS = 'Too many keyword arguments'
ERR_MULT_VALUES_FOR_ARG = 'Multiple values for arguments'
ERR_MISSING_POS_ARGS = 'Missing positional arguments'
ERR_MISSING_KWONLY_ARGS = 'Missing keyword-only arguments'
ERR_POSONLY_PASSED_AS_KW = 'Positional-only argument passed as keyword argument'


def bind_args(func: FunctionType, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """Bind values from `args` and `kwargs` to corresponding arguments of `func`

    :param func: function to be inspected
    :param args: positional arguments to be bound
    :param kwargs: keyword arguments to be bound
    :return: `dict[argument_name] = argument_value` if binding was successful,
             raise TypeError with one of `ERR_*` error descriptions otherwise
    """

    code = func.__code__
    arg_count = code.co_argcount
    pos_only_count = code.co_posonlyargcount
    kw_only_count = code.co_kwonlyargcount
    names = code.co_varnames

    res: dict[str, Any] = {}

    varargs_name = None
    if code.co_flags & CO_VARARGS:
        varargs_name = names[arg_count + kw_only_count]

    varkw_name = None
    if code.co_flags & CO_VARKEYWORDS:
        varkw_name = names[arg_count + kw_only_count + (1 if code.co_flags & CO_VARARGS else 0)]
        res[varkw_name] = {}

    if len(args) > arg_count:
        if not (code.co_flags & CO_VARARGS):
            raise TypeError(ERR_TOO_MANY_POS_ARGS)
        for i in range(arg_count):
            res[names[i]] = args[i]
        res[varargs_name] = args[arg_count:] # type: ignore
    else:
        for i in range(len(args)):
            res[names[i]] = args[i]
        if varargs_name:
            res[varargs_name] = ()

    pos_only_names = names[:pos_only_count]
    pos_or_kw_names = names[pos_only_count:arg_count]
    kw_only_names = names[arg_count : arg_count + kw_only_count]

    for kw, val in kwargs.items():
        if kw in pos_or_kw_names or kw in kw_only_names:
            if kw in res:
                raise TypeError(ERR_MULT_VALUES_FOR_ARG)
            res[kw] = val
        elif varkw_name:
            res[varkw_name][kw] = val
        elif kw in pos_only_names:
            raise TypeError(ERR_POSONLY_PASSED_AS_KW)
        else:
            raise TypeError(ERR_TOO_MANY_KW_ARGS)

    if func.__defaults__:
        num_defaults = len(func.__defaults__)
        for i, default_val in enumerate(func.__defaults__):
            name = names[arg_count - num_defaults + i]
            if name not in res:
                res[name] = default_val

    if func.__kwdefaults__:
        for name, default_val in func.__kwdefaults__.items():
            if name not in res:
                res[name] = default_val

    for i in range(arg_count):
        if names[i] not in res:
            raise TypeError(ERR_MISSING_POS_ARGS)

    for i in range(arg_count, arg_count + kw_only_count):
        if names[i] not in res:
            raise TypeError(ERR_MISSING_KWONLY_ARGS)

    return res
