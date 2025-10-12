import typing as tp
import heapq



def merge(input_streams: tp.Sequence[tp.IO[bytes]], output_stream: tp.IO[bytes]) -> None:
    """
    Merge input_streams in output_stream
    :param input_streams: list of input streams. Contains byte-strings separated by "\n". Nonempty stream ends with "\n"
    :param output_stream: output stream. Contains byte-strings separated by "\n". Nonempty stream ends with "\n"
    :return: None
    """
    heap = []

    for i, stream in enumerate(input_streams):
        line = stream.readline()
        if line:
            num = int(line.strip())
            heapq.heappush(heap, (num, i, stream))

    while heap:
        num, idx, stream = heapq.heappop(heap)
        output_stream.write(f"{num}\n".encode())
        next_line = stream.readline()
        if next_line:
            next_num = int(next_line.strip())
            heapq.heappush(heap, (next_num, idx, stream))
