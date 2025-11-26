import datetime
import functools

def profiler(func):  # type: ignore
    """
    Returns profiling decorator, which counts calls of function
    and measure last function execution time.
    Results are stored as function attributes: `calls`, `last_time_taken`
    :param func: function to decorate
    :return: decorator, which wraps any function passed
    """
    calls_total = 0
    in_progress = 0

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        nonlocal calls_total, in_progress

        is_top = (in_progress == 0)
        if is_top:
            calls_total = 0
            start = datetime.datetime.now()

        in_progress += 1
        calls_total += 1

        try:
            return func(*args, **kwargs)
        finally:
            in_progress -= 1
            if is_top:
                end = datetime.datetime.now()
                wrapper.calls = calls_total
                wrapper.last_time_taken = (end - start).total_seconds()

    wrapper.calls = 0
    wrapper.last_time_taken = 0.0

    return wrapper
