import typing as tp


def reformat_git_log(inp: tp.IO[str], out: tp.IO[str]) -> None:
    """Reads git log from `inp` stream, reformats it and prints to `out` stream

    Expected input format: `<sha-1>\t<date>\t<author>\t<email>\t<message>`
    Output format: `<first 7 symbols of sha-1>.....<message>`
    """
    ans = ""
    for log in inp.split('\n'):
        begin = log[:6]
        end = log.split('\t')[-1]
        dots = 80 - len(begin) - len(end)
        ans += begin + '.' * dots + end + '\n'

    return ans
