import numpy as np
import numpy.typing as npt


def add_zeros(x: npt.NDArray[np.int_]) -> npt.NDArray[np.int_]:
    """
    Add zeros between values of given array
    :param x: array,
    :return: array with zeros inserted
    """
    if len(x) == 0:
        return np.asarray([])
    x = np.asarray(x)
    n = x.size
    out = np.zeros(2 * n - 1, dtype=x.dtype)
    out[0::2] = x

    return out
