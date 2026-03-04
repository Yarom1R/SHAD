import builtins
import dis
import types
import typing as tp
import operator

NULL = object()

class Frame:
    def __init__(self,
                 frame_code: types.CodeType,
                 frame_builtins: dict[str, tp.Any],
                 frame_globals: dict[str, tp.Any],
                 frame_locals: dict[str, tp.Any]) -> None:
        self.code = frame_code
        self.builtins = frame_builtins
        self.globals = frame_globals
        self.locals = frame_locals
        self.data_stack: tp.Any = []
        self.return_value = None
        self.yielded_value = None
        self.return_occured = False
        self.yield_occured = False

        self.instructions = list(dis.get_instructions(self.code))
        self.offset_to_index = {instr.offset: i for i, instr in enumerate(self.instructions)}
        self.instruction_pointer = 0

    def top(self) -> tp.Any:
        return self.data_stack[-1]

    def pop(self) -> tp.Any:
        return self.data_stack.pop()

    def push(self, *values: tp.Any) -> None:
        self.data_stack.extend(values)

    def popn(self, n: int) -> tp.Any:
        if n > 0:
            returned = self.data_stack[-n:]
            self.data_stack[-n:] = []
            return returned
        return []

    def run(self) -> tp.Any:
        self.yield_occured = False
        self.return_occured = False

        while self.instruction_pointer < len(self.instructions):
            instruction = self.instructions[self.instruction_pointer]
            self.instruction_pointer += 1

            opname = instruction.opname.lower() + '_op'
            if hasattr(self, opname):
                getattr(self, opname)(instruction)


            if self.yield_occured:
                return self.yielded_value

            if self.return_occured:
                return self.return_value

        return self.return_value


    def resume_op(self, instr: dis.Instruction) -> None:
        pass

    def push_null_op(self, instr: dis.Instruction) -> None:
        self.push(NULL)

    def precall_op(self, instr: dis.Instruction) -> None:
        pass

    def load_const_op(self, instr: dis.Instruction) -> None:
        self.push(instr.argval)

    def load_name_op(self, instr: dis.Instruction) -> None:
        name = instr.argval
        if name in self.locals:
            val = self.locals[name]
        elif name in self.globals:
            val = self.globals[name]
        elif name in self.builtins:
            val = self.builtins[name]
        else:
            raise NameError(f"name '{name}' is not defined")

        self.push(val)

    def load_global_op(self, instr: dis.Instruction) -> None:
        name = instr.argval
        if name in self.globals:
            val = self.globals[name]
        elif name in self.builtins:
            val = self.builtins[name]
        else:
            raise NameError(f"global name '{name}' is not defined")

        self.push(val)
        #type: ignore
        if instr.arg & 1:
            self.push(NULL)

    def store_global_op(self, instr: dis.Instruction) -> None:
        self.globals[instr.argval] = self.pop()

    def store_name_op(self, instr: dis.Instruction) -> None:
        self.locals[instr.argval] = self.pop()

    def call_op(self, instr: dis.Instruction) -> None:
        arg_count = instr.argval
        arguments = self.popn(arg_count)

        maybe_self = self.pop()
        f = self.pop()

        if maybe_self is not NULL:
            arguments.insert(0, maybe_self)

        if f is None:
            raise TypeError("Found None instead of callable on stack. Check LOAD_GLOBAL order.")

        result = f(*arguments)
        self.push(result)

    def binary_op_op(self, instr: dis.Instruction) -> None:
        BINARY_OPS = {
            0: operator.add, 1: operator.and_, 2: operator.floordiv,
            3: operator.lshift, 4: operator.matmul, 5: operator.mul,
            6: operator.mod, 7: operator.or_, 8: operator.pow,
            9: operator.rshift, 10: operator.sub, 11: operator.truediv,
            12: operator.xor, 13: operator.iadd, 14: operator.iand,
            15: operator.ifloordiv, 16: operator.ilshift, 17: operator.imatmul,
            18: operator.imul, 19: operator.imod, 20: operator.ior,
            21: operator.ipow, 22: operator.irshift, 23: operator.isub,
            24: operator.itruediv, 25: operator.ixor,
        }
        rhs = self.pop()
        lhs = self.pop()
        #type: ignore
        operation = BINARY_OPS.get(instr.arg)
        if operation is None:
            raise NotImplementedError(f"Binary operation {instr.arg} ({instr.argval}) not supported")
        self.push(operation(lhs, rhs))

    def make_function_op(self, instr: dis.Instruction) -> None:
        code_obj = self.pop()

        def bind_args(func: types.FunctionType, *args: tp.Any, **kwargs: tp.Any) -> dict[str, tp.Any]:
            """Bind values from `args` and `kwargs` to corresponding arguments of `func`

            :param func: function to be inspected
            :param args: positional arguments to be bound
            :param kwargs: keyword arguments to be bound
            :return: `dict[argument_name] = argument_value` if binding was successful,
                    raise TypeError with one of `ERR_*` error descriptions otherwise
            """
            CO_VARARGS, CO_VARKEYWORDS = 4, 8
            code = func.__code__
            arg_count = code.co_argcount
            pos_only_count = code.co_posonlyargcount
            kw_only_count = code.co_kwonlyargcount
            names = code.co_varnames

            res: dict[str, tp.Any] = {}

            varargs_name = None
            if code.co_flags & CO_VARARGS:
                varargs_name = names[arg_count + kw_only_count]

            varkw_name = None
            if code.co_flags & CO_VARKEYWORDS:
                varkw_name = names[arg_count + kw_only_count + (1 if code.co_flags & CO_VARARGS else 0)]
                res[varkw_name] = {}

            if len(args) > arg_count:
                if not (code.co_flags & CO_VARARGS):
                    raise TypeError()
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
                        raise TypeError()
                    res[kw] = val
                elif varkw_name:
                    res[varkw_name][kw] = val
                elif kw in pos_only_names:
                    raise TypeError()
                else:
                    raise TypeError()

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
                    raise TypeError()

            for i in range(arg_count, arg_count + kw_only_count):
                if names[i] not in res:
                    raise TypeError()

            return res


        user_fn = UserFunction(code_obj, self.globals, self.builtins, bind_args)
        self.push(user_fn)

    def return_value_op(self, instr: dis.Instruction) -> None:
        self.return_value = self.pop()
        self.return_occured = True

    def return_const_op(self, instr: dis.Instruction) -> None:
        self.return_value = instr.argval
        self.return_occured = True

    def pop_top_op(self, instr: dis.Instruction) -> None:
        self.pop()

    def unpack_sequence_op(self, instr: dis.Instruction):
        seq = self.pop()
        items = list(seq)
        if len(items) != instr.arg:
            raise ValueError(f"Expected {instr.arg} values to unpack, got {len(items)}")
        for item in reversed(items):
            self.push(item)

    def compare_op_op(self, instr: dis.Instruction):
        COMPARE_OPS = {
            0: operator.lt, 1: operator.le,
            2: operator.eq, 3: operator.ne,
            4: operator.gt, 5: operator.ge,
        }
        #type: ignore
        opi = instr.arg >> 5
        #type: ignore
        coerce_to_bool = bool(instr.arg & 16)

        rhs = self.pop()
        lhs = self.pop()
        result = COMPARE_OPS[opi](lhs, rhs)

        if coerce_to_bool:
            result = bool(result)

        self.push(result)

    def pop_jump_if_false_op(self, instr: dis.Instruction):
        val = self.pop()
        if val is False:
            self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def pop_jump_if_true_op(self, instr: dis.Instruction):
        val = self.pop()
        if val is True:
            self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def jump_forward_op(self, instr: dis.Instruction):
        self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def jump_backward_op(self, instr: dis.Instruction):
        self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def to_bool_op(self, instr: dis.Instruction):
        val = self.pop()
        self.push(bool(val))

    def get_iter_op(self, instr: dis.Instruction):
        self.push(iter(self.pop()))

    def for_iter_op(self, instr: dis.Instruction):
        iterator = self.top()
        try:
            val = next(iterator)
            self.push(val)
        except StopIteration:
            self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def end_for_op(self, instr: dis.Instruction):
        pass

    def binary_slice_op(self, instr: dis.Instruction):
        end = self.pop()
        start = self.pop()
        container = self.pop()
        self.push(container[start:end])

    def build_slice_op(self, instr: dis.Instruction):
        if instr.arg == 2:
            end = self.pop()
            start = self.pop()
            self.push(slice(start, end))
        elif instr.arg == 3:
            step = self.pop()
            end = self.pop()
            start = self.pop()
            self.push(slice(start, end, step))
        else:
            raise TypeError()

    def delete_subscr_op(self, instr: dis.Instruction):
        key = self.pop()
        container = self.pop()
        del container[key]


    def build_list_op(self, instr: dis.Instruction):
        count = instr.arg
        if count == 0:
            value = []
        else:
            #type: ignore
            value = list(self.popn(count))
        self.push(value)

    def store_slice_op(self, instr: dis.Instruction):
        end = self.pop()
        start = self.pop()
        container = self.pop()
        values = self.pop()
        container[start:end] = values

    def list_extend_op(self, instr: dis.Instruction):
        i = instr.arg
        seq = self.pop()
        list.extend(self.data_stack[-i], seq)

    def build_const_key_map_op(self, instr: dis.Instruction):
        count = instr.arg
        keys = self.pop()
        #type: ignore
        items = self.popn(count)
        dct = {key: item for key, item in zip(keys, items)}
        self.push(dct)

    def build_set_op(self, instr: dis.Instruction):
        count = instr.arg
        if count == 0:
            value = set({})
        else:
            #type: ignore
            value = set(self.popn(count))
        self.push(value)

    def set_update_op(self, instr: dis.Instruction):
        seq = self.pop()
        set.update(self.data_stack[-instr.arg], seq)

    def binary_subscr_op(self, instr: dis.Instruction):
        key = self.pop()
        container = self.pop()
        self.push(container[key])

    def convert_value_op(self, instr: dis.Instruction):
        oparg = instr.arg
        value = self.pop()
        if oparg == 1:
            result = str(value)
        elif oparg == 2:
            result = repr(value)
        elif oparg == 3:
            result = ascii(value)
        else:
            raise ValueError()
        self.push(result)

    def format_simple_op(self, instr: dis.Instruction):
        value = self.pop()
        result = value.__format__("")
        self.push(result)

    def build_string_op(self, instr: dis.Instruction):
        #type: ignore
        strings = self.popn(instr.arg)
        result = ''.join(strings)
        self.push(result)

    def store_subscr_op(self, instr: dis.Instruction):
        key = self.pop()
        container = self.pop()
        value = self.pop()
        container[key] = value

    def load_fast_op(self, instr: dis.Instruction):
        self.push(self.locals[instr.argval])

    def store_fast_op(self, instr: dis.Instruction):
        self.locals[instr.argval] = self.pop()

    def load_attr_op(self, instr: dis.Instruction):
        namei = instr.arg
        op = instr.argval
        obj = self.pop()
        #type: ignore
        if namei & 1:
            attr = getattr(obj, op)
            if isinstance(attr, types.MethodType):
                self.push(attr.__func__)
                self.push(attr.__self__)
            else:
                self.push(attr)
                self.push(NULL)
        else:
            self.push(getattr(obj, op))

    def load_assertion_error_op(self, instr: dis.Instruction):
        self.push(AssertionError)

    def raise_varargs_op(self, instr: dis.Instruction):
        argc = instr.arg
        if argc == 0:
            raise
        elif argc == 1:
            raise self.pop()
        elif argc == 2:
            cause = self.pop()
            exc = self.pop()
            raise exc from cause

    def return_generator_op(self, instr: dis.Instruction):
        gen = VMGenerator(self)
        #type: ignore
        self.return_value = gen
        self.return_occured = True

    def yield_value_op(self, instr: dis.Instruction):
        self.yielded_value = self.pop()
        self.yield_occured = True

    def call_intrinsic_1_op(self, instr: dis.Instruction) -> None:
        val = self.pop()
        intrinsic_idx = instr.arg

        result = None

        if intrinsic_idx == 1:
            print(val)
            result = None

        elif intrinsic_idx == 2:
            self._import_star(val)
            result = None

        elif intrinsic_idx == 3:

            if isinstance(val, StopIteration):
                result = val.value
            else:
                result = val

        elif intrinsic_idx == 5:
            result = +val

        elif intrinsic_idx == 6:
            result = tuple(val)

        elif intrinsic_idx == 11:

            result = tp.Generic.__class_getitem__(val) if hasattr(tp, "Generic") else val

        elif intrinsic_idx == 12:
            if hasattr(tp, "TypeAliasType"):
                result = tp.TypeAliasType(val[0], val[2], type_params=val[1])
            else:
                result = val[2]
        elif intrinsic_idx == 7:
            result = tp.TypeVar(*val) if isinstance(val, tuple) else tp.TypeVar(val)
        elif intrinsic_idx == 8:
            #type: ignore
            result = tp.ParamSpec(val)
        elif intrinsic_idx == 9:
            #type: ignore
            result = tp.TypeVarTuple(val)
        else:
            raise NotImplementedError(f"Intrinsic function 1 with index {intrinsic_idx} is not implemented")

        self.push(result)

    def _import_star(self, module: tp.Any) -> None:
        """
        Вспомогательный метод для реализации INTRINSIC_IMPORT_STAR.
        Копирует атрибуты модуля в локальные переменные фрейма.
        """

        if hasattr(module, "__all__"):
            names = module.__all__
        else:
            names = [name for name in dir(module) if not name.startswith('_')]

        for name in names:
            self.locals[name] = getattr(module, name)

    def reraise_op(self, instr: dis.Instruction):
        exc = self.pop()
        #type: ignore
        if instr.arg > 0:
            _lasti = self.pop()
        if isinstance(exc, BaseException):
            raise exc
        else:
            raise TypeError("RERAISE: Top of stack is not an exception")

class VMGenerator:
    def __init__(self, frame):
        self.frame = frame

    def __iter__(self):
        return self

    def __next__(self):
        return self.send(None)

    def send(self, value):
        if self.frame.instruction_pointer >= len(self.frame.instructions):
            raise StopIteration

        self.frame.push(value)

        result = self.frame.run()

        if self.frame.yield_occured:
            return result
        else:
            res = self.frame.return_value
            self.frame.return_value = None
            raise StopIteration(res)

class UserFunction:
    def __init__(self, code: types.CodeType, globals_dict: dict, builtins_dict: dict, bind_args_func: tp.Callable):
        self.__code__ = code
        self.__globals__ = globals_dict
        self.__builtins__ = builtins_dict
        self.__defaults__ = None
        self.__kwdefaults__ = None
        self.__annotations__ = {}
        self.__closure__ = None
        self.__name__ = code.co_name
        self.__qualname__ = code.co_qualname
        self.bind_args = bind_args_func

    def __call__(self, *args, **kwargs):
        parsed_args = self.bind_args(self, *args, **kwargs)
        frame = Frame(self.__code__, self.__builtins__, self.__globals__, parsed_args)
        return frame.run()


class VirtualMachine:
    def run(self, code_obj: types.CodeType) -> tp.Any:
        globals_context: dict[str, tp.Any] = {}
        builtins_dict = builtins.__dict__
        if '__builtins__' not in globals_context:
            globals_context['__builtins__'] = builtins_dict

        frame = Frame(code_obj, builtins_dict, globals_context, globals_context)
        return frame.run()
