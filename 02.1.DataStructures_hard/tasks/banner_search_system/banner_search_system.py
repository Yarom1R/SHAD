import string
from collections import defaultdict
import heapq

def normalize(text: str) -> str:
    """
    Removes punctuation and digits and convert to lower case
    :param text: text to normalize
    :return: normalized query
    """
    translator = str.maketrans('', '', string.punctuation + string.digits)
    return text.translate(translator).lower()

def get_words(query: str) -> list[str]:
    """
    Split by words and leave only words with letters greater than 3
    :param query: query to split
    :return: filtered and split query by words
    """
    return [word for word in query.split() if len(word) > 3]

def build_index(banners: list[str]) -> dict[str, list[int]]:
    """
    Create index from words to banners ids with preserving order and without repetitions
    :param banners: list of banners for indexation
    :return: mapping from word to banners ids
    """
    index = defaultdict(list)
    for idx, banner in enumerate(banners):
        normalized_banner = normalize(banner)
        words = get_words(normalized_banner)
        for word in set(words):
            index[word].append(idx)
    return dict(index)

def get_banner_indices_by_query(query: str, index: dict[str, list[int]]) -> list[int]:
    """
    Extract banners indices from index, if all words from query contains in indexed banner
    :param query: query to find banners
    :param index: index to search banners
    :return: list of indices of suitable banners
    """
    normalized_query = normalize(query)
    words = get_words(normalized_query)

    if not words:
        return []

    banner_lists = []
    for word in words:
        if word not in index:
            return []
        banner_lists.append(index[word])

    if len(banner_lists) == 1:
        return banner_lists[0]

    heap = []
    pointers = [0] * len(banner_lists)

    for i, lst in enumerate(banner_lists):
        if pointers[i] < len(lst):
            heapq.heappush(heap, (lst[pointers[i]], i))
            pointers[i] += 1

    result = []
    prev = None
    count = 0

    while heap:
        current, list_idx = heapq.heappop(heap)

        if current == prev:
            count += 1
        else:
            if prev is not None and count == len(words):
                result.append(prev)
            prev = current
            count = 1

        if pointers[list_idx] < len(banner_lists[list_idx]):
            next_val = banner_lists[list_idx][pointers[list_idx]]
            heapq.heappush(heap, (next_val, list_idx))
            pointers[list_idx] += 1

    if prev is not None and count == len(words):
        result.append(prev)

    return result



#########################
# Don't change this code
#########################

def get_banners(
        query: str,
        index: dict[str, list[int]],
        banners: list[str]
        ) -> list[str]:
    """
    Extract banners matched to queries
    :param query: query to match
    :param index: word-banner_ids index
    :param banners: list of banners
    :return: list of matched banners
    """
    indices = get_banner_indices_by_query(query, index)
    return [banners[i] for i in indices]

#########################
