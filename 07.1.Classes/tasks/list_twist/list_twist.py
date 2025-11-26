from collections import UserList
import typing as tp


class ListTwist(UserList[tp.Any]):
    """
    List-like class with additional attributes:
        * reversed, R - return reversed list
        * first, F - insert or retrieve first element;
                     Undefined for empty list
        * last, L -  insert or retrieve last element;
                     Undefined for empty list
        * size, S -  set or retrieve size of list;
                     If size less than list length - truncate to size;
                     If size greater than list length - pad with Nones
    """

    _ALIAS_MAP = {
        "R": "reversed",
        "F": "first",
        "L": "last",
        "S": "size",
    }

    def __getattr__(self, name: str):
        name = self._ALIAS_MAP.get(name, name)

        if name == "reversed":
            return list(reversed(self.data))

        if name == "first":
            return self.data[0]

        if name == "last":
            return self.data[-1]

        if name == "size":
            return len(self.data)

        raise AttributeError(name)

    def __setattr__(self, name: str, value):
        if name in ("data", "_ALIAS_MAP"):
            object.__setattr__(self, name, value)
            return

        name = self._ALIAS_MAP.get(name, name)

        if name == "first":
            self.data[0] = value
            return

        if name == "last":
            self.data[-1] = value
            return

        if name == "size":
            current = len(self.data)
            if value < current:
                del self.data[value:]
            elif value > current:
                self.data.extend([None] * (value - current))
            return

        object.__setattr__(self, name, value)
