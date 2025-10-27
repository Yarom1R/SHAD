import typing as tp
from collections import Counter


def get_min_to_drop(seq: tp.Sequence[tp.Any]) -> int:
    """
    :param seq: sequence of elements
    :return: number of elements need to drop to leave equal elements
    """
    counter = Counter(seq)
    return len(seq) - counter.most_common(1)[0][1]


print(get_min_to_drop([1, 2, 3, 1]))