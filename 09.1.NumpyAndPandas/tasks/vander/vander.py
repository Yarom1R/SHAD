import numpy as np
import numpy.typing as npt


def vander(array: npt.NDArray[np.float64 | np.int_]) -> npt.NDArray[np.float64]:
    """
    Create a Vandermod matrix from the given vector.
    :param array: input array,
    :return: vandermonde matrix
    """
    x = np.asarray(array, dtype=float).reshape(-1, 1)
    n = x.size
    powers = np.multiply.accumulate(np.repeat(x, n, axis=1), axis=1)
    ones = np.ones((n, 1), dtype=float)
    return np.concatenate((ones, powers[:, :-1]), axis=1)

