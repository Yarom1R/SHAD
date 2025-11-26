import sys

def run_calc(context=None):
    if context is None:
        context = {}

    globals_safe = {"__builtins__": {}}
    globals_safe.update(context)

    locals_safe = {}

    for line in sys.stdin:
        line = line.rstrip('\n')

        print(">>> ", end="")

        if not line.strip():
            print()
            continue

        result = eval(line, globals_safe, locals_safe)

        print(result)
    print(">>> ")

