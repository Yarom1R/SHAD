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
                 frame_locals: dict[str, tp.Any],
                 closure: tp.Optional[tuple] = None) -> None:
        self.code = frame_code
        self.builtins = frame_builtins
        self.globals = frame_globals
        self.locals = frame_locals
        self.data_stack: tp.Any = []
        self.return_value = None
        self.yielded_value = None
        self.return_occured = False
        self.yield_occured = False
        self.last_exception = None

        self.instructions = list(dis.get_instructions(self.code))
        self.offset_to_index = {instr.offset: i for i, instr in enumerate(self.instructions)}
        self.instruction_pointer = 0
        self.cells: dict[str, types.CellType] = {}
        self.closure = closure

        self.exception_handlers = self._parse_exception_table()

    def _parse_exception_table(self):
        table = self.code.co_exceptiontable
        handlers = []
        i = 0
        while i < len(table):
            def get_varint():
                nonlocal i
                res = 0
                while True:
                    b = table[i]
                    i += 1
                    res = (res << 7) | (b & 63)
                    if not (b & 64):
                        return res

            start = get_varint() * 2
            length = get_varint() * 2
            target = get_varint() * 2
            stack_info = get_varint()

            handlers.append({
                'start': start,
                'end': start + length,
                'target': target,
                'stack_depth': stack_info >> 1,
                'lasti': bool(stack_info & 1)
            })
        return handlers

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
            current_offset = instruction.offset
            self.instruction_pointer += 1

            try:
                opname = instruction.opname.lower() + '_op'
                if hasattr(self, opname):
                    getattr(self, opname)(instruction)

                if self.yield_occured:
                    return self.yielded_value
                if self.return_occured:
                    return self.return_value

            except BaseException as e:
                #type: ignore
                self.last_exception = e
                handler = None
                for h in self.exception_handlers:
                    if h['start'] <= current_offset < h['end']:
                        handler = h
                        break

                if handler:
                    # КРИТИЧЕСКИ ВАЖНО: Очистка стека до нужной глубины
                    while len(self.data_stack) > handler['stack_depth']:
                        self.pop()

                    if handler['lasti']:
                        self.push(current_offset)

                    self.push(e)
                    self.instruction_pointer = self.offset_to_index[handler['target']]
                else:
                    raise e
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
        # сняли аргументы
        arguments = self.popn(arg_count)

        if not self.data_stack:
            raise RuntimeError("CALL: стек пуст — нет функции для вызова")

        def is_callable(x):
            try:
                return callable(x)
            except Exception:
                return False

        f = None
        maybe_self = None

        # смотрим вершину стека (без pop)
        top = self.data_stack[-1]

        # Special-case: два подряд callable (decorator, foo) и arg_count == 0
        # => нижний callable — фактическая функция (decorator), верхний — аргумент (foo)
        if is_callable(top) and len(self.data_stack) >= 2 and is_callable(self.data_stack[-2]) and arg_count == 0:
            maybe_self = self.pop()   # верхний — аргумент
            f = self.pop()            # нижний — функция
        else:
            # если сверху NULL (PUSH_NULL) -> функция под ним
            if top is NULL:
                self.pop()  # снимаем NULL
                if not self.data_stack:
                    raise RuntimeError("CALL: после NULL нет функции на стеке")
                f = self.pop()
                maybe_self = NULL
            else:
                # если верх — callable -> обычный случай
                if is_callable(top):
                    f = self.pop()
                    maybe_self = None
                else:
                    # возможно порядок (maybe_self, func) -> функция ниже верхнего
                    if len(self.data_stack) >= 2 and is_callable(self.data_stack[-2]):
                        maybe_self = self.pop()  # снимаем maybe_self
                        f = self.pop()           # снимаем функцию
                    else:
                        stack_snapshot = list(self.data_stack)
                        raise TypeError(
                            f"CALL: не удалось найти callable на стеке. "
                            f"arg_count={arg_count}, top={repr(top)}, stack={stack_snapshot}"
                        )

        # если maybe_self реальный объект (не NULL и не None) — вставляем его первым аргументом
        if maybe_self is not None and maybe_self is not NULL:
            arguments.insert(0, maybe_self)

        # --- Спецобработка __build_class__ ---
        if getattr(f, "__name__", "") == "__build_class__":
            # expected args: (body_callable, name, *bases)
            if not arguments:
                raise TypeError("__build_class__ called without body/name")
            body = arguments[0]
            if len(arguments) < 2:
                raise TypeError("__build_class__ called without class name")
            name = arguments[1]
            bases = tuple(arguments[2:]) if len(arguments) > 2 else ()

            # Если body — наш UserFunction, выполним его (получим namespace)
            if isinstance(body, UserFunction):
                namespace = body()
            else:
                # если это обычный callable — просто вызов
                namespace = body()

            if not isinstance(namespace, dict):
                raise TypeError("__build_class__ body must return a mapping for class namespace")

            # Установим __module__ если нужно
            module_name = namespace.get("__module__", self.globals.get("__name__"))
            namespace.setdefault("__module__", module_name)
            #type: ignore
            cls = type(name, bases, namespace)
            self.push(cls)
            return

        if not is_callable(f):
            stack_snapshot = list(self.data_stack)
            raise TypeError(
                f"CALL: попытка вызова не-callable объекта {repr(f)}. "
                f"args={arguments}, remaining_stack={stack_snapshot}"
            )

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

    def set_function_attribute_op(self, instr: dis.Instruction) -> None:
        func = self.pop()
        attr_val = self.pop()

        flag = instr.arg
        #type: ignore
        if flag & 0x01:
            func.__defaults__ = attr_val
        #type: ignore
        if flag & 0x02:
            func.__kwdefaults__ = attr_val
        #type: ignore
        if flag & 0x04:
            func.__annotations__ = attr_val
        #type: ignore
        if flag & 0x08:
            func.__closure__ = attr_val

        self.push(func)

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

    def pop_jump_if_none_op(self, instr: dis.Instruction):
        val = self.pop()
        if val is None:
            self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def pop_jump_if_not_none_op(self, instr: dis.Instruction):
        val = self.pop()
        if val is not None:
            self.instruction_pointer = self.offset_to_index[instr.jump_target]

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
        target_list = self.data_stack[-i]
        list.extend(target_list, seq)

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
        name = instr.argval
        if isinstance(name, tuple):
            name = name[0]

        val = self.locals.get(name, NULL)
        if val is NULL:
            raise UnboundLocalError(f"local variable '{name}' referenced before assignment")
        self.push(val)

    def _get_names(self, argval: tp.Any) -> list[str]:
        if isinstance(argval, tuple):
            return list(argval)
        if isinstance(argval, str) and "," in argval:
            return [n.strip() for n in argval.split(",")]
        return [argval]

    def load_fast_load_fast_op(self, instr: dis.Instruction):
        attr = instr.argval
        if isinstance(attr, str):
            names = [n.strip() for n in attr.split(",")]
        else:
            names = attr

        val1 = self.locals.get(names[0], NULL)
        val2 = self.locals.get(names[1], NULL)

        if val1 is NULL:
            raise UnboundLocalError(f"local variable '{names[0]}' referenced before assignment")
        if val2 is NULL:
            raise UnboundLocalError(f"local variable '{names[1]}' referenced before assignment")

        self.push(val1)
        self.push(val2)

    def store_fast_op(self, instr: dis.Instruction):
        name = instr.argval
        if isinstance(name, tuple):
            name = name[0]
        self.locals[name] = self.pop()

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
            if self.last_exception is not None:
                raise self.last_exception
            else:
                raise RuntimeError("No active exception to reraise")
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

    def import_name_op(self, instr: dis.Instruction):
        fromlist = self.pop()
        level = self.pop()
        module_name = instr.argval

        module = builtins.__import__(
            module_name,
            self.globals,
            self.locals,
            fromlist,
            level
        )

        self.push(module)

    def import_from_op(self, instr: dis.Instruction):
        module = self.top()
        name = instr.argval

        attr = getattr(module, name)
        self.push(attr)

    def call_kw_op(self, instr: dis.Instruction):
        argc = instr.argval
        kw_names = self.pop()

        num_kwargs = len(kw_names)
        num_pos_args = argc - num_kwargs

        all_values = self.popn(argc)
        pos_args = all_values[:num_pos_args]
        kw_values = all_values[num_pos_args:]

        kwargs = dict(zip(kw_names, kw_values))

        maybe_self = self.pop()
        f = self.pop()

        if maybe_self is not NULL and maybe_self is not None:
            pos_args.insert(0, maybe_self)


        result = f(*pos_args, **kwargs)

        self.push(result)

    def load_fast_and_clear_op(self, instr: dis.Instruction):
        name = instr.argval
        if isinstance(name, tuple):
            name = name[0]

        val = self.locals.get(name, NULL)
        self.locals[name] = NULL
        self.push(val)

    def swap_op(self, instr: dis.Instruction):
        #type: ignore
        self.data_stack[-instr.arg], self.data_stack[-1] = self.data_stack[-1], self.data_stack[-instr.arg]

    def list_append_op(self, instr: dis.Instruction):
        item = self.pop()
        list.append(self.data_stack[-instr.arg], item)

    def store_fast_load_fast_op(self, instr: dis.Instruction):
        val = self.pop()
        name = instr.argval
        if isinstance(name, tuple):
            name = name[0]

        self.locals[name] = val
        self.push(val)

    def build_tuple_op(self, instr: dis.Instruction):
        count = instr.arg
        if count == 0:
            val = ()
        else:
            #type: ignore
            val = tuple(self.popn(count))
        self.push(val)

    def build_map_op(self, instr: dis.Instruction):
        count = instr.arg
        if count == 0:
            dct = {}
        else:
            #type: ignore
            items = self.popn(2 * count)
            dct = dict(zip(items[::2], items[1::2]))
        self.push(dct)

    def map_add_op(self, instr: dis.Instruction):
        val = self.pop()
        key = self.pop()
        dict.__setitem__(self.data_stack[-instr.arg], key, val)

    def set_add_op(self, instr: dis.Instruction):
        item = self.pop()
        set.add(self.data_stack[-instr.arg], item)

    def copy_op(self, instr: dis.Instruction):
        i = instr.arg
        assert i > 0 #type: ignore
        self.push(self.data_stack[-i])

    def is_op_op(self, instr: dis.Instruction):

        invert = instr.arg
        rhs = self.pop()
        lhs = self.pop()

        if invert == 0:
            self.push(lhs is rhs)
        elif invert == 1:
            self.push(lhs is not rhs)

    def unary_negative_op(self, instr: dis.Instruction):
        self.push(-self.pop())

    def unary_not_op(self, instr:  dis.Instruction):
        val = self.pop()
        if not isinstance(val, bool):
            raise TypeError(f"UNARY_NOT expected bool, got {type(val)}")

        self.push(not val)

    def unary_invert_op(self, instr: dis.Instruction):
        self.push(~self.pop())

    def store_attr_op(self, instr: dis.Instruction):
        obj = self.pop()
        val = self.pop()
        name = instr.argval
        setattr(obj, name, val)

    def delete_attr_op(self, instr: dis.Instruction):
        obj = self.pop()
        name = instr.argval
        delattr(obj, name)

    def delete_name_op(self, instr: dis.Instruction):
        name = instr.argval
        if name in self.locals:
            del self.locals[name]
        elif name in self.globals:
            del self.globals[name]
        else:
            raise NameError(f"name '{name}' is not defined")

    def delete_fast_op(self, instr: dis.Instruction):
        name = instr.argval
        if name in self.locals:
            del self.locals[name]
        else:
            raise UnboundLocalError(f"name '{name}' is not defined")

    def load_fast_check_op(self, instr: dis.Instruction):
        name = instr.argval
        if name in self.locals:
            self.push(self.locals[name])
        else:
            raise UnboundLocalError(f"name '{name}' is not defined")

    def load_build_class_op(self, instr: dis.Instruction):
        self.push(self.builtins['__build_class__'])

    def contains_op_op(self, instr: dis.Instruction):
        invert = instr.arg
        rhs = self.pop()
        lhs = self.pop()

        if invert == 0:
            self.push(lhs in rhs)
        elif invert == 1:
            self.push(lhs not in rhs)

    def copy_free_vars_op(self, instr: dis.Instruction):
        n = instr.arg
        if self.closure:
            #type: ignore
            for i in range(n):
                name = self.code.co_freevars[i]
                #type: ignore
                self.locals[name] = self.closure[i]

    def make_cell_op(self, instr: dis.Instruction):
        name = instr.argval
        val = self.locals.get(name, NULL)
        if val is not NULL:
            self.locals[name] = types.CellType(val)
        else:
            self.locals[name] = types.CellType()

    def load_deref_op(self, instr: dis.Instruction):
        name = instr.argval
        cell = self.locals[name]
        try:
            val = cell.cell_contents
            self.push(val)
        except ValueError:
            raise NameError(f"free variable '{name}' referenced before assignment in enclosing scope")

    def store_deref_op(self, instr: dis.Instruction):
        val = self.pop()
        name = instr.argval
        cell = self.locals[name]
        cell.cell_contents = val

    def get_yield_from_iter_op(self, instr: dis.Instruction):
        val = self.top()
        if isinstance(val, types.GeneratorType) or isinstance(val, types.CoroutineType):
            pass
        else:
            self.push(iter(self.pop()))

    def jump_backward_no_interrupt_op(self, instr: dis.Instruction):
        self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def call_function_ex_op(self, instr: dis.Instruction):
        flags = instr.arg
        #type: ignore
        if flags & 0x01:
            kwargs = self.pop()
            if not isinstance(kwargs, dict):
                kwargs = dict(kwargs)
        else:
            kwargs = {}

        args_iterable = self.pop()
        pos_args = list(args_iterable)

        maybe_self = self.pop()

        if maybe_self is NULL:
            f = self.pop()
        elif maybe_self is not None:
            f = self.pop()
            pos_args.insert(0, maybe_self)
        else:
            f = maybe_self

        if not callable(f):
            raise TypeError(f"'{type(f).__name__}' object is not callable")

        result = f(*pos_args, **kwargs)
        self.push(result)

    def dict_merge_op(self, instr: dis.Instruction):
        mapping = self.pop()
        target_dict = self.data_stack[-instr.arg]
        if not isinstance(target_dict, dict):
            raise TypeError("DICT_MERGE: target must be a dict")
        target_dict.update(mapping)

    def store_fast_store_fast_op(self, instr: dis.Instruction):
        names = instr.argval
        if isinstance(names, str):
            names = [n.strip() for n in names.split(",")]

        val1 = self.pop()
        val2 = self.pop()

        self.locals[names[0]] = val1
        self.locals[names[1]] = val2

    def send_op(self, instr: dis.Instruction):
        val = self.pop()
        subgen = self.top()

        try:
            is_gen = isinstance(subgen, (types.GeneratorType, VMGenerator))

            if is_gen:
                res = subgen.send(val)
            else:
                if val is None:
                    res = next(subgen)
                elif hasattr(subgen, 'send'):
                    res = subgen.send(val)
                else:
                    raise TypeError("can't send non-None value to a just-started generator")

            self.push(res)

        except StopIteration as e:
            self.push(getattr(e, 'value', None))
            if instr.jump_target is not None:
                self.instruction_pointer = self.offset_to_index[instr.jump_target]

    def end_send_op(self, instr: dis.Instruction):
        val = self.pop()
        self.pop()
        self.push(val)

    def cleanup_throw_op(self, instr: dis.Instruction):
        val = self.top()
        if isinstance(val, StopIteration):
            self.pop()
            self.pop()
            self.pop()
            self.push(val.value)
        else:
            raise val

    def pop_except_op(self, instr: dis.Instruction):
        self.pop()
        self.last_exception = None

    def check_exc_match_op(self, instr: dis.Instruction):
        match_type = self.pop()
        exc = self.top()

        if isinstance(exc, type):
            result = issubclass(exc, match_type)
        else:
            result = isinstance(exc, match_type)

        self.push(result)

    def push_exc_info_op(self, instr: dis.Instruction):
        val = self.pop()
        self.push(self.last_exception)
        self.push(val)

    def nop_op(self, instr: dis.Instruction):
        pass

    def extended_arg_op(self, instr: dis.Instruction):
        pass

    def unpack_ex_op(self, instr: dis.Instruction):
        seq = self.pop()
        items = list(seq)
        #type: ignore
        before = instr.arg & 0xFF
        #type: ignore
        after = instr.arg >> 8

        if len(items) < before + after:
            raise ValueError(f"not enough values to unpack (expected at least {before + after}, got {len(items)})")

        suffix = items[len(items) - after:] if after > 0 else []
        prefix = items[:before]
        if after > 0:
            starred = items[before : len(items) - after]
        else:
            starred = items[before:]

        for i in range(len(suffix) - 1, -1, -1):
            self.push(suffix[i])

        self.push(list(starred))

        for i in range(len(prefix) - 1, -1, -1):
            self.push(prefix[i])

    def call_intrinsic_2_op(self, instr: dis.Instruction) -> None:
        arg2 = self.pop()
        arg1 = self.pop()
        intrinsic_idx = instr.arg
        result = None

        if intrinsic_idx == 1:
            orig_eg = arg1
            exits = arg2

            if not exits and orig_eg is None:
                result = None
            elif not exits:
                result = orig_eg
            else:
                effective_exits = [e for e in exits if e is not None]
                if orig_eg is not None:
                    effective_exits.append(orig_eg)

                if len(effective_exits) == 0:
                    result = None
                elif len(effective_exits) == 1:
                    result = effective_exits[0]
                else:
                    result = BaseExceptionGroup("", effective_exits)

        elif intrinsic_idx == 2:
            #type: ignore
            result = tp.TypeVar(arg1, bound=arg2)

        elif intrinsic_idx == 3:
            #type: ignore
            result = tp.TypeVar(arg1, *arg2)

        elif intrinsic_idx == 4:
            arg1.__type_params__ = arg2
            result = arg1

        elif intrinsic_idx == 5:
            arg1.__type_params__ = arg2
            result = arg1

        else:
            raise NotImplementedError(f"Intrinsic function 2 with index {intrinsic_idx} is not implemented")

        self.push(result)

def check_eg_match_op(self, instr: dis.Instruction):
        match_type = self.pop()
        value = self.top() # Peek

        if not isinstance(value, BaseException):
            self.push(None)
            return

        match = None
        rest = None

        if isinstance(value, BaseExceptionGroup):
            match, rest = value.split(match_type)
        elif isinstance(value, match_type):
            match = value
            rest = None
        else:
            match = None

        if match is not None:
            # ВАЖНО: Синтаксис except* всегда оборачивает результат в группу
            if not isinstance(match, BaseExceptionGroup):
                match = BaseExceptionGroup("", [match])

            self.pop() # Снимаем оригинал
            self.push(rest)
            self.push(match)
        else:
            # Не совпало: оригинал остается на STACK[-2], сверху None
            self.push(None)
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
            self.frame.return_occured = False
            raise StopIteration(res)

class UserFunction:
    def __init__(self, code, globals_dict, builtins_dict, bind_args_func):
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

    def __get__(self, instance, owner):
        if instance is None:
            return self
        return types.MethodType(self, instance)

    def __call__(self, *args, **kwargs):
        f_locals = self.bind_args(self, *args, **kwargs)

        frame = Frame(self.__code__, self.__builtins__, self.__globals__, f_locals)
        if self.__closure__:
            frame.closure = self.__closure__

        result = frame.run()

        # Эта часть остается для корректного возврата пространства имен класса
        if result is None and isinstance(frame.locals, dict) and "__module__" in frame.locals:
            return frame.locals

        return result

class VirtualMachine:
    def run(self, code_obj: types.CodeType) -> tp.Any:
        globals_context: dict[str, tp.Any] = {
            '__name__': '__main__',
            '__builtins__': builtins.__dict__,
            '__doc__': None,
            '__package__': None,
        }
        builtins_dict = builtins.__dict__
        frame = Frame(code_obj, builtins_dict, globals_context, globals_context)
        return frame.run()
