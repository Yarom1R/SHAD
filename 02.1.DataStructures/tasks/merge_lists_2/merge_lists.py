import typing as tp
import heapq


def merge(sorted_lists: tp.Sequence[tp.Sequence[int]]) -> list[int]:
    """
    :param seq: sequence of sorted sequences
    :return: merged sorted list
    """
    if not sorted_lists:
        return []

    heap = []
    for list_index, lst in enumerate(sorted_lists):
        if lst:
            heapq.heappush(heap, (lst[0], list_index, 0))

    result = []

    while heap:
        value, list_index, element_index = heapq.heappop(heap)
        result.append(value)

        next_index = element_index + 1
        if next_index < len(sorted_lists[list_index]):
            next_value = sorted_lists[list_index][next_index]
            heapq.heappush(heap, (next_value, list_index, next_index))

    return result
