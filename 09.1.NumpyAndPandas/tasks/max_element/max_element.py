import numpy as np
import numpy.typing as npt


def max_element(array: npt.NDArray[np.int_]) -> int | None:
    """
    Return max element before zero for input array.
    If appropriate elements are absent, then return None
    :param array: array,
    :return: max element value or None
    """
    array = np.asarray(array)
    zero_positions = np.where(array == 0)[0]
    after_positions = zero_positions + 1
    after_positions = after_positions[after_positions < array.size]

    if after_positions.size == 0:
        return None

    return int(array[after_positions].max())
