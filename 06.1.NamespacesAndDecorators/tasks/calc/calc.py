import sys

def run_calc(context=None):
    if context is None:
        context = {}

    # Полностью отключаем builtins
    globals_safe = {"__builtins__": {}}
    globals_safe.update(context)

    locals_safe = {}

    for line in sys.stdin:
        line = line.rstrip('\n')

        # Печатаем приглашение
        print(">>> ", end="")

        # Пустые строки просто выводят приглашение
        if not line.strip():
            print()
            continue

        # Пытаемся вычислить выражение
        result = eval(line, globals_safe, locals_safe)

        # Печатаем результат
        print(result)

    # После EOF
    print(">>> ")

