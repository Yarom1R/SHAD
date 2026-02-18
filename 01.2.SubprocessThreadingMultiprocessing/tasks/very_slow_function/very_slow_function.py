import time
import threading
import multiprocessing


def very_slow_function(x: int) -> int:
    """Function which calculates square of given number really slowly
    :param x: given number
    :return: number ** 2
    """
    time.sleep(0.3)
    return x ** 2

def calc_squares_simple(bound: int) -> list[int]:
    """Function that calculates squares of numbers in range [0; bound)
    :param bound: positive upper bound for range
    :return: list of squared numbers
    """
    return [very_slow_function(item) for item in range(bound)]

def calc_squares_multithreading(bound: int) -> list[int]:
    """Function that calculates squares of numbers in range [0; bound)
    using threading.Thread
    :param bound: positive upper bound for range
    :return: list of squared numbers
    """
    results = [0] * bound
    def worker(i):
        results[i] = very_slow_function(i)

    batch_size = 10
    for start in range(0, bound, batch_size):
        end = min(start + batch_size, bound)
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(start, end)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    return results

def calc_squares_multiprocessing(bound: int) -> list[int]:
    """Function that calculates squares of numbers in range [0; bound)
    using multiprocessing.Pool
    :param bound: positive upper bound for range
    :return: list of squared numbers
    """
    with multiprocessing.Pool() as pool:
        result = pool.map(very_slow_function, range(bound))

    return result
