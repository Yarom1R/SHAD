from abc import abstractmethod, ABC
import typing as tp
import string
import heapq

TRow = dict[str, tp.Any]
TRowsIterable = tp.Iterable[TRow]
TRowsGenerator = tp.Generator[TRow, None, None]


class Operation(ABC):
    @abstractmethod
    def __call__(self, rows: TRowsIterable, *args: tp.Any, **kwargs: tp.Any) -> TRowsGenerator:
        pass


class Read(Operation):
    def __init__(self, filename: str, parser: tp.Callable[[str], TRow]) -> None:
        self._filename = filename
        self._parser = parser

    def __call__(self, *args: tp.Any, **kwargs: tp.Any) -> TRowsGenerator:
        with open(self._filename) as f:
            for line in f:
                yield self._parser(line)


class ReadIterFactory(Operation):
    def __init__(self, name: str) -> None:
        self._name = name

    def __call__(self, *args: tp.Any, **kwargs: tp.Any) -> TRowsGenerator:
        for row in kwargs[self._name]():
            yield row

class Mapper(ABC):
    @abstractmethod
    def __call__(self, row: TRow) -> TRowsGenerator:
        pass


class Map(Operation):
    def __init__(self, mapper: Mapper) -> None:
        self._mapper = mapper

    def __call__(self, rows: TRowsIterable, *args: tp.Any, **kwargs: tp.Any) -> TRowsGenerator:
        for row in rows:
            yield from self._mapper(row)


class DummyMapper(Mapper):
    def __call__(self, row: TRow) -> TRowsGenerator:
        yield row


class FilterPunctuation(Mapper):
    """Left only non-punctuation symbols (uses ASCII punctuation set)."""
    def __init__(self, column: str):
        self._column = column
        self._punct = set(string.punctuation)

    def __call__(self, row: TRow) -> TRowsGenerator:
        val = row[self._column]
        new_val = ''.join(ch for ch in val if ch not in self._punct)
        yield {**row, self._column: new_val.strip()}


class LowerCase(Mapper):
    def __init__(self, column: str):
        self._column = column

    def __call__(self, row: TRow) -> TRowsGenerator:
        yield {**row, self._column: row[self._column].lower()}


class Split(Mapper):
    """
    Streaming split: does not create whole list of parts.
    If separator is None: split on whitespace (including NBSP '\u00A0' treated as whitespace for tests).
    If separator provided: split by that string.
    """
    def __init__(self, column: str, separator: str | None = None) -> None:
        self._column = column
        self._sep = separator

    def __call__(self, row: TRow) -> TRowsGenerator:
        s = row[self._column]
        if self._sep is None:
            buf_chars: list[str] = []
            for ch in s:
                if ch.isspace() or ch == '\u00A0':
                    if buf_chars:
                        yield {**row, self._column: ''.join(buf_chars)}
                        buf_chars = []
                else:
                    buf_chars.append(ch)
            if buf_chars:
                yield {**row, self._column: ''.join(buf_chars)}
        else:
            sep = self._sep
            if sep == '':
                yield {**row, self._column: s}
                return
            start = 0
            seplen = len(sep)
            while True:
                idx = s.find(sep, start)
                if idx == -1:
                    yield {**row, self._column: s[start:]}
                    break
                yield {**row, self._column: s[start:idx]}
                start = idx + seplen


class Product(Mapper):
    def __init__(self, columns: tp.Sequence[str], result_column: str = 'product') -> None:
        self._columns = columns
        self._result_column = result_column

    def __call__(self, row: TRow) -> TRowsGenerator:
        prod = 1
        for c in self._columns:
            prod *= row[c]
        yield {**row, self._result_column: prod}


class Filter(Mapper):
    def __init__(self, condition: tp.Callable[[TRow], bool]) -> None:
        self._condition = condition

    def __call__(self, row: TRow) -> TRowsGenerator:
        if self._condition(row):
            yield row


class Project(Mapper):
    def __init__(self, columns: tp.Sequence[str]) -> None:
        self._columns = columns

    def __call__(self, row: TRow) -> TRowsGenerator:
        yield {c: row[c] for c in self._columns}

class Reducer(ABC):
    @abstractmethod
    def __call__(self, group_key: tuple[str, ...], rows: TRowsIterable) -> TRowsGenerator:
        pass


class Reduce(Operation):
    """
    Streaming grouping reduce. Assumes incoming rows are sorted by keys.
    Important: even if reducer doesn't fully consume group's iterator, Reduce will exhaust the group
    to advance the input iterator and avoid infinite loops.
    """
    def __init__(self, reducer: Reducer, keys: tp.Sequence[str]) -> None:
        self._reducer = reducer
        self._keys = keys

    def __call__(self, rows: TRowsIterable, *args: tp.Any, **kwargs: tp.Any) -> TRowsGenerator:
        it = iter(rows)
        try:
            next_row = next(it)
        except StopIteration:
            return
            yield  # pragma: no cover

        while next_row is not None:
            cur_key = tuple(next_row[k] for k in self._keys)

            def group_gen():
                nonlocal next_row
                yield next_row
                for r in it:
                    if tuple(r[k] for k in self._keys) != cur_key:
                        next_row = r
                        return
                    yield r
                next_row = None
                return

            g = group_gen()
            yield from self._reducer(self._keys, g)
            for _ in g:
                pass


class FirstReducer(Reducer):
    def __call__(self, group_key: tuple[str, ...], rows: TRowsIterable) -> TRowsGenerator:
        it = iter(rows)
        try:
            r = next(it)
        except StopIteration:
            return
            yield  # pragma: no cover
        yield r


class TopN(Reducer):
    """
    Keep top N by given column. Uses a min-heap of size N to be memory-efficient.
    Works for numeric and string keys (no unary minus on value).
    """
    def __init__(self, column: str, n: int) -> None:
        self._column = column
        self._n = n

    def __call__(self, group_key: tuple[str, ...], rows: TRowsIterable) -> TRowsGenerator:
        h: list[tuple[tp.Any, int, TRow]] = []
        idx = 0
        for r in rows:
            v = r[self._column]
            if len(h) < self._n:
                heapq.heappush(h, (v, -idx, r))
            else:
                if v > h[0][0]:
                    heapq.heapreplace(h, (v, -idx, r))
            idx += 1
        h.sort(key=lambda x: (x[0], x[1]), reverse=True)
        for _, _, row in h:
            yield row


class TermFrequency(Reducer):
    """
    For each distinct token (value in words_column) in the group produce a row:
    { key_fields..., words_column: token, result_column: token_count / total_count }
    Streaming counts: we don't store full group rows, only counts and sample to copy keys.
    """
    def __init__(self, words_column: str, result_column: str = 'tf') -> None:
        self._words_column = words_column
        self._result_column = result_column

    def __call__(self, group_key: tuple[str, ...], rows: TRowsIterable) -> TRowsGenerator:
        it = iter(rows)
        try:
            first = next(it)
        except StopIteration:
            return
            yield  # pragma: no cover

        counts: dict[tp.Any, int] = {}
        total = 1
        counts[first[self._words_column]] = counts.get(first[self._words_column], 0) + 1

        for r in it:
            w = r[self._words_column]
            counts[w] = counts.get(w, 0) + 1
            total += 1

        base: TRow = {k: first[k] for k in group_key}
        for token, cnt in counts.items():
            out = dict(base)
            out[self._words_column] = token
            out[self._result_column] = cnt / total
            yield out


class Count(Reducer):
    def __init__(self, column: str) -> None:
        self._column = column

    def __call__(self, group_key: tuple[str, ...], rows: TRowsIterable) -> TRowsGenerator:
        it = iter(rows)
        try:
            first = next(it)
        except StopIteration:
            return
            yield  # pragma: no cover

        cnt = 1
        for _ in it:
            cnt += 1
        base: TRow = {k: first[k] for k in group_key}
        base[self._column] = cnt
        yield base


class Sum(Reducer):
    def __init__(self, column: str) -> None:
        self._column = column

    def __call__(self, group_key: tuple[str, ...], rows: TRowsIterable) -> TRowsGenerator:
        it = iter(rows)
        try:
            first = next(it)
        except StopIteration:
            return
            yield  # pragma: no cover

        total = first[self._column]
        for r in it:
            total += r[self._column]
        base: TRow = {k: first[k] for k in group_key}
        base[self._column] = total
        yield base


class Joiner(ABC):
    def __init__(self, suffix_a: str = '_1', suffix_b: str = '_2') -> None:
        self._a_suffix = suffix_a
        self._b_suffix = suffix_b

    @abstractmethod
    def __call__(self, keys: tp.Sequence[str], rows_a: TRowsIterable, rows_b: TRowsIterable) -> TRowsGenerator:
        pass


def _merge_two_rows(keys: tp.Sequence[str], a: TRow, b: TRow, suf_a: str, suf_b: str) -> TRow:
    """
    Merge two rows a and b:
    - key columns copied once
    - for non-key columns, if name conflict: add suffixes
    """
    res: TRow = {}
    for k in keys:
        if k in a:
            res[k] = a[k]
        else:
            res[k] = b[k]

    for k, v in a.items():
        if k in keys:
            continue
        if k in b:
            res[k + suf_a] = v
        else:
            res[k] = v

    for k, v in b.items():
        if k in keys:
            continue
        if k in a:
            res[k + suf_b] = v
        else:
            res[k] = v

    return res

class Join(Operation):
    def __init__(self, joiner: Joiner, keys: tp.Sequence[str]):
        self._keys = tuple(keys)
        self._joiner = joiner

    def __call__(self, rows_a: TRowsIterable, rows_b: TRowsIterable, *args: tp.Any, **kwargs: tp.Any) -> TRowsGenerator:
        itA = iter(rows_a)
        itB = iter(rows_b)

        try:
            curA = next(itA)
        except StopIteration:
            curA = None

        try:
            curB = next(itB)
        except StopIteration:
            curB = None

        def make_group_gen_a(key_val):
            nonlocal curA
            def gen():
                nonlocal curA
                yield curA
                for r in itA:
                    if tuple(r[k] for k in self._keys) != key_val:
                        curA = r
                        return
                    yield r
                curA = None
                return
            return gen

        def make_group_gen_b(key_val):
            nonlocal curB
            def gen():
                nonlocal curB
                yield curB
                for r in itB:
                    if tuple(r[k] for k in self._keys) != key_val:
                        curB = r
                        return
                    yield r
                curB = None
                return
            return gen

        while curA is not None or curB is not None:
            keyA = tuple(curA[k] for k in self._keys) if curA is not None else None
            keyB = tuple(curB[k] for k in self._keys) if curB is not None else None

            if keyB is None or (keyA is not None and keyA < keyB):
                key_val = keyA
                gA = make_group_gen_a(key_val)()
                yield from self._joiner(self._keys, gA, iter(()))
                for _ in gA:
                    pass
                continue

            if keyA is None or (keyB is not None and keyB < keyA):
                key_val = keyB
                gB = make_group_gen_b(key_val)()
                yield from self._joiner(self._keys, iter(()), gB)
                for _ in gB:
                    pass
                continue

            key_val = keyA
            gA = make_group_gen_a(key_val)()
            gB = make_group_gen_b(key_val)()

            yield from self._joiner(self._keys, gA, gB)

            for _ in gA:
                pass
            for _ in gB:
                pass


class InnerJoiner(Joiner):
    def __call__(self, keys: tp.Sequence[str], rows_a: TRowsIterable, rows_b: TRowsIterable) -> TRowsGenerator:
        itA = iter(rows_a)
        itB = iter(rows_b)

        try:
            a0 = next(itA)
        except StopIteration:
            return
            yield
        try:
            b0 = next(itB)
        except StopIteration:
            return
            yield

        yield _merge_two_rows(keys, a0, b0, self._a_suffix, self._b_suffix)

        bufA = [a0]
        bufB = [b0]
        while True:
            advanced = False
            try:
                b = next(itB)
                bufB.append(b)
                for a in bufA:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            try:
                a = next(itA)
                bufA.append(a)
                for b in bufB:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            if not advanced:
                break


class LeftJoiner(Joiner):
    def __call__(self, keys: tp.Sequence[str], rows_a: TRowsIterable, rows_b: TRowsIterable) -> TRowsGenerator:
        itA = iter(rows_a)
        itB = iter(rows_b)
        try:
            a0 = next(itA)
        except StopIteration:
            return
            yield
        try:
            b0 = next(itB)
        except StopIteration:
            yield dict(a0)
            for a in itA:
                yield dict(a)
            return

        yield _merge_two_rows(keys, a0, b0, self._a_suffix, self._b_suffix)
        bufA = [a0]
        bufB = [b0]

        while True:
            advanced = False
            try:
                b = next(itB)
                bufB.append(b)
                for a in bufA:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            try:
                a = next(itA)
                bufA.append(a)
                for b in bufB:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            if not advanced:
                break



class RightJoiner(Joiner):
    def __call__(self, keys: tp.Sequence[str], rows_a: TRowsIterable, rows_b: TRowsIterable) -> TRowsGenerator:
        itA = iter(rows_a)
        itB = iter(rows_b)
        try:
            b0 = next(itB)
        except StopIteration:
            return
            yield
        try:
            a0 = next(itA)
        except StopIteration:
            yield dict(b0)
            for b in itB:
                yield dict(b)
            return

        yield _merge_two_rows(keys, a0, b0, self._a_suffix, self._b_suffix)
        bufA = [a0]
        bufB = [b0]

        while True:
            advanced = False
            try:
                a = next(itA)
                bufA.append(a)
                for b in bufB:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            try:
                b = next(itB)
                bufB.append(b)
                for a in bufA:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            if not advanced:
                break


class OuterJoiner(Joiner):
    def __call__(self, keys: tp.Sequence[str], rows_a: TRowsIterable, rows_b: TRowsIterable) -> TRowsGenerator:
        itA = iter(rows_a)
        itB = iter(rows_b)

        try:
            a0 = next(itA)
        except StopIteration:
            a0 = None
        try:
            b0 = next(itB)
        except StopIteration:
            b0 = None

        if a0 is None and b0 is None:
            return
            yield
        if a0 is None:
            yield dict(b0)
            for b in itB:
                yield dict(b)
            return
        if b0 is None:
            yield dict(a0)
            for a in itA:
                yield dict(a)
            return

        yield _merge_two_rows(keys, a0, b0, self._a_suffix, self._b_suffix)
        bufA = [a0]
        bufB = [b0]

        while True:
            advanced = False
            try:
                b = next(itB)
                bufB.append(b)
                for a in bufA:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            try:
                a = next(itA)
                bufA.append(a)
                for b in bufB:
                    yield _merge_two_rows(keys, a, b, self._a_suffix, self._b_suffix)
                advanced = True
            except StopIteration:
                pass

            if not advanced:
                break
