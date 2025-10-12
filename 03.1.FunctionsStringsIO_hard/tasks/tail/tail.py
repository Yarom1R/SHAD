import typing as tp
from pathlib import Path


def tail(filename: Path, lines_amount: int = 10, output: tp.IO[bytes] | None = None) -> None:
    """
    :param filename: file to read lines from (the file can be very large)
    :param lines_amount: number of lines to read
    :param output: stream to write requested amount of last lines from file
                   (if nothing specified stdout will be used)
    """
    chunk_size = 4096
    if lines_amount <= 0:
        return

    with open(filename, 'rb') as file:
        file.seek(0, 2)
        file_size = file.tell()

        buffer = bytearray(chunk_size)
        mv = memoryview(buffer)

        lines_found = 0
        position = file_size

        while position > 0 and lines_found < lines_amount:
            read_size = min(chunk_size, position)
            position -= read_size
            file.seek(position)
            bytes_read = file.readinto(mv[:read_size])

            if bytes_read == 0:
                break

            chunk_data = mv[:bytes_read]
            for i in range(bytes_read - 1, -1, -1):
                if chunk_data[i] == ord('\n'):
                    lines_found += 1
                    if lines_found == lines_amount:
                        position += i + 1
                        break

        file.seek(position)
        output.buffer.write(file.read())
