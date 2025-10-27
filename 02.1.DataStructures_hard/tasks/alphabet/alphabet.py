import enum


class Status(enum.Enum):
    NEW = 0
    EXTRACTED = 1
    FINISHED = 2


def extract_alphabet(
        graph: dict[str, set[str]]
        ) -> list[str]:
    """
    Extract alphabet from graph
    :param graph: graph with partial order
    :return: alphabet
    """
    status = {char: Status.NEW for char in graph}
    result = []
    
    def dfs(node):
        if status[node] == Status.FINISHED:
            return
        status[node] = Status.EXTRACTED
        for neighbor in graph[node]:
            dfs(neighbor)
        status[node] = Status.FINISHED
        result.append(node)
    
    for node in sorted(graph.keys()):
        if status[node] == Status.NEW:
            dfs(node)
    
    return result[::-1]
    


def build_graph(
        words: list[str]
        ) -> dict[str, set[str]]:
    """
    Build graph from ordered words. Graph should contain all letters from words
    :param words: ordered words
    :return: graph
    """
    graph = {}
    # Собираем все уникальные символы
    for word in words:
        for char in word:
            graph.setdefault(char, set())
    
    # Строим отношения порядка из соседних слов
    for i in range(len(words) - 1):
        w1, w2 = words[i], words[i + 1]
        for c1, c2 in zip(w1, w2):
            if c1 != c2:
                graph[c1].add(c2)
                break

    return graph


#########################
# Don't change this code
#########################

def get_alphabet(
        words: list[str]
        ) -> list[str]:
    """
    Extract alphabet from sorted words
    :param words: sorted words
    :return: alphabet
    """
    graph = build_graph(words)
    return extract_alphabet(graph)

#########################
