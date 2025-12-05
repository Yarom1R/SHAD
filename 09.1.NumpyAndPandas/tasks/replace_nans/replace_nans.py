import numpy as np
import numpy.typing as npt


def replace_nans(matrix: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """
    Replace all nans in matrix with average of other values.
    If all values are nans, then return zero matrix of the same size.
    :param matrix: matrix,
    :return: replaced matrix
    """
    matrix = np.asarray(matrix)
    nan_mask = np.isnan(matrix)
    non_nan_values = matrix[~nan_mask]
    if non_nan_values.size == 0:
        return np.zeros_like(matrix)
    mean_val = non_nan_values.mean()
    result = matrix.copy()
    result[nan_mask] = mean_val

    return result
