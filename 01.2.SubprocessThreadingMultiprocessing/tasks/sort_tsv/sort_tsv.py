from pathlib import Path
import subprocess


def python_sort(file_in: Path, file_out: Path) -> None:
    """
    Sort tsv file using python built-in sort
    :param file_in: tsv file to read from
    :param file_out: tsv file to write to
    """
    with open(file_in, 'r') as f:
        lines = []
        for line in f:
            num = line.split()[-1]
            string = line[:len(line) - len(num) - 1]
            lines.append((string, num))
        lines.sort(key=lambda x: (int(x[1]), x[0]))
    with open(file_out, 'w') as f:
        for line in lines:
            f.write(line[0] + line[1] + '\n')


def util_sort(file_in: Path, file_out: Path) -> None:
    """
    Sort tsv file using sort util
    :param file_in: tsv file to read from
    :param file_out: tsv file to write to
    """

    result = subprocess.run(
        ['sort', '-k2n', '-k1', file_in],
        stdout = subprocess.PIPE,
        stdin = subprocess.PIPE,
        text = True
    )
    with open(file_out, 'w') as f:
        for line in result.stdout.splitlines():
                f.write(line + '\n')

