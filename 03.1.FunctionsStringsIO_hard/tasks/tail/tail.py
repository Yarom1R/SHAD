import sys
from pathlib import Path
from typing import IO


def tail(filename: Path, lines_amount: int = 10, output: IO[bytes] | None = None) -> None:
    """
    :param filename: file to read lines from (the file can be very large)
    :param lines_amount: number of lines to read
    :param output: stream to write requested amount of last lines from file
                   (if nothing specified stdout will be used)
    """
    if lines_amount <= 0:
        return
        
    if output is None:
        output = sys.stdout.buffer

    with open(filename, 'rb') as f:
        file_size = f.seek(0, 2)  # Move to end to get file size
        if file_size == 0:
            return

        # If we need all lines or more than file has, read from beginning
        f.seek(0)
        data = f.read()
        lines = data.split(b'\n')
        # Remove empty last line if file ends with newline
        if lines and not lines[-1]:
            lines.pop()
        
        start_idx = max(0, len(lines) - lines_amount)
        for line in lines[start_idx:]:
            output.write(line + b'\n')