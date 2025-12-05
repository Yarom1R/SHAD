import numpy as np
import numpy.typing as npt


def vander(array: npt.NDArray[np.float64 | np.int_]) -> npt.NDArray[np.float64]:
    """
    Create a Vandermod matrix from the given vector.
    :param array: input array,
    :return: vandermonde matrix
    """
    x = np.asarray(array, dtype=float)
    n = x.size
    powers = np.arange(0, n, dtype=float)
    return x.reshape(-1, 1) ** powers
