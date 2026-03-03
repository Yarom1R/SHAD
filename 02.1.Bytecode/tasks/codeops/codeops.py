import types
import dis
from collections import defaultdict


def count_operations(source_code: types.CodeType) -> dict[str, int]:
    """Count byte code operations in given source code.

    :param source_code: the bytecode operation names to be extracted from
    :return: operation counts
    """
    operation_counts = defaultdict(int)
    for instruction in dis.get_instructions(source_code):
        operation_counts[instruction.opname] += 1
        if 'code' in str(instruction.argval):
            temp_dct = count_operations(instruction.argval)
            for k in temp_dct:
                operation_counts[k] += temp_dct[k]
    
    return dict(operation_counts)


source_code="""
def f():
    a = 1
f()
"""
op_counts={
    'CALL': 1,
    'LOAD_CONST': 2,
    'LOAD_NAME': 1,
    'MAKE_FUNCTION': 1,
    'POP_TOP': 1,
    'PUSH_NULL': 1,
    'RESUME': 2,
    'RETURN_CONST': 2,
    'STORE_FAST': 1,
    'STORE_NAME': 1,
}

print(count_operations(compile(source_code, '<string>', 'exec')))