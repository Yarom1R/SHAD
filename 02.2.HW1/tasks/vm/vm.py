import builtins
import dis
import types
import typing as tp
import operator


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
        for instruction in dis.get_instructions(self.code):
            opname = instruction.opname.lower() + "_op"
            if hasattr(self, opname):
                # Передаем объект instruction целиком
                getattr(self, opname)(instruction)
        return self.return_value

    # --- Обновленные методы (принимают instr вместо arg) ---

    def resume_op(self, instr: dis.Instruction) -> None:
        pass

    def push_null_op(self, instr: dis.Instruction) -> None:
        self.push(None)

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
        
        # Если в LOAD_NAME в будущем понадобится поддержка NULL бита:
        self.push(val)

    def load_global_op(self, instr: dis.Instruction) -> None:
        # В 3.11+ проверяем флаг PUSH_NULL
        name = instr.argval
        if name in self.globals:
            val = self.globals[name]
        elif name in self.builtins:
            val = self.builtins[name]
        else:
            raise NameError(f"global name '{name}' is not defined")

        # 2. ПОРЯДОК ДЛЯ CALL 3.13: [Callable, NULL/Self]
        # Значит Callable должен быть глубже в стеке
        self.push(val) 
        
        if instr.arg & 1:
            self.push(None)

    def store_global_op(self, instr: dis.Instruction) -> None:
        self.globals[instr.argval] = self.pop()

    def store_name_op(self, instr: dis.Instruction) -> None:
        self.locals[instr.argval] = self.pop()

    def call_op(self, instr: dis.Instruction) -> None:
        arg_count = instr.argval
        arguments = self.popn(arg_count)
        
        # Теперь self.pop() достанет None (NULL), а следующий pop() - функцию
        maybe_self = self.pop()
        f = self.pop()

        if maybe_self is not None:
            arguments.insert(0, maybe_self)

        if f is None:
            # Это защита от дебага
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
        # Используем instr.arg для получения кода операции (13 для +=)
        operation = BINARY_OPS.get(instr.arg)
        if operation is None:
            raise NotImplementedError(f"Binary operation {instr.arg} ({instr.argval}) not supported")
        self.push(operation(lhs, rhs))

    def make_function_op(self, instr: dis.Instruction) -> None:
        code_obj = self.pop()

        # Используйте вашу полную версию bind_args здесь
        def bind_args(func, *args, **kwargs):
            code = func.__code__
            arg_count = code.co_argcount
            names = code.co_varnames
            res = {}
            for i, val in enumerate(args):
                if i < len(names):
                    res[names[i]] = val
            if func.__defaults__:
                num_defaults = len(func.__defaults__)
                for i, default in enumerate(func.__defaults__):
                    name = names[arg_count - num_defaults + i]
                    if name not in res:
                        res[name] = default
            return res

        user_fn = UserFunction(code_obj, self.globals, self.builtins, bind_args)
        self.push(user_fn)

    def return_value_op(self, instr: dis.Instruction) -> None:
        self.return_value = self.pop()

    def return_const_op(self, instr: dis.Instruction) -> None:
        self.return_value = instr.argval

    def pop_top_op(self, instr: dis.Instruction) -> None:
        self.pop()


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
        # При вызове функции создаем фрейм с захваченными глобалами
        frame = Frame(self.__code__, self.__builtins__, self.__globals__, parsed_args)
        return frame.run()


class VirtualMachine:
    def run(self, code_obj: types.CodeType) -> tp.Any:
        # Глобальный контекст для запускаемого скрипта
        globals_context: dict[str, tp.Any] = {}
        # Используем встроенные функции текущего процесса
        builtins_dict = builtins.__dict__
        if '__builtins__' not in globals_context:
            globals_context['__builtins__'] = builtins_dict
            
        frame = Frame(code_obj, builtins_dict, globals_context, globals_context)
        return frame.run()