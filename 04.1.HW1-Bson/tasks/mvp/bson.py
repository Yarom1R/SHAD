import struct
from datetime import datetime, timezone
from typing import Any

_TYPE_DOUBLE = 0x01
_TYPE_STRING = 0x02
_TYPE_DOCUMENT = 0x03
_TYPE_ARRAY = 0x04
_TYPE_BINARY = 0x05
_TYPE_BOOLEAN = 0x08
_TYPE_UTC_DATETIME = 0x09
_TYPE_NULL = 0x0A
_TYPE_INT32 = 0x10
_TYPE_INT64 = 0x12

_INT32_MIN = -2**31
_INT32_MAX = 2**31 - 1


def _pack_cstring(s: str) -> bytes:
    b = s.encode('utf-8')
    return b + b'\x00'


def _pack_string_value(s: str) -> bytes:
    b = s.encode('utf-8')
    length = len(b) + 1
    return struct.pack('<i', length) + b + b'\x00'


def _marshal_document(doc: dict) -> bytes:
    """Return full BSON document bytes (including int32 size and trailing 0)."""
    parts = []
    for key in sorted(doc.keys()):
        val = doc[key]
        parts.append(_marshal_element(key, val))
    body = b''.join(parts)
    total_size = 4 + len(body) + 1
    return struct.pack('<i', total_size) + body + b'\x00'


def _marshal_element(key: str, value: Any) -> bytes:
    """Return element encoded bytes (type byte + cstring key + value-bytes)."""
    key_cs = _pack_cstring(key)
    if isinstance(value, float):
        return bytes([_TYPE_DOUBLE]) + key_cs + struct.pack('<d', value)
    if isinstance(value, str):
        return bytes([_TYPE_STRING]) + key_cs + _pack_string_value(value)
    if isinstance(value, dict):
        embedded = _marshal_document(value)
        return bytes([_TYPE_DOCUMENT]) + key_cs + embedded
    if isinstance(value, (list, tuple)):
        parts = []
        for i, v in enumerate(value):
            parts.append(_marshal_element(str(i), v))
        body = b''.join(parts)
        total_size = 4 + len(body) + 1
        embedded = struct.pack('<i', total_size) + body + b'\x00'
        return bytes([_TYPE_ARRAY]) + key_cs + embedded
    if isinstance(value, (bytes, bytearray)):
        bval = bytes(value)
        length = len(bval)
        return bytes([_TYPE_BINARY]) + key_cs + struct.pack('<i', length) + bytes([0]) + bval
    if isinstance(value, bool):
        return bytes([_TYPE_BOOLEAN]) + key_cs + (b'\x01' if value else b'\x00')
    if value is None:
        return bytes([_TYPE_NULL]) + key_cs
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("datetime must have tzinfo")
        ts = value.astimezone(timezone.utc).timestamp()
        ms = int(ts * 1000)
        return bytes([_TYPE_UTC_DATETIME]) + key_cs + struct.pack('<q', ms)
    if isinstance(value, int):
        if _INT32_MIN <= value <= _INT32_MAX:
            return bytes([_TYPE_INT32]) + key_cs + struct.pack('<i', value)
        else:
            return bytes([_TYPE_INT64]) + key_cs + struct.pack('<q', value)

    raise TypeError(f"Unsupported type for BSON marshal: {type(value)!r}")


def marshal(data: dict) -> bytes:
    """
    Marshal a Python dict into BSON bytes.
    Assumes input is a dict with supported types (see spec).
    """
    if not isinstance(data, dict):
        raise TypeError("marshal expects a dict as top-level document")
    return _marshal_document(data)



class _Reader:
    def __init__(self, b: bytes):
        self._mv = memoryview(b)
        self._off = 0
        self._len = len(b)

    def read(self, n: int) -> bytes:
        if self._off + n > self._len:
            raise EOFError("Unexpected end of buffer")
        res = self._mv[self._off:self._off + n].tobytes()
        self._off += n
        return res

    def read_byte(self) -> int:
        return self.read(1)[0]

    def read_cstring(self) -> str:
        start = self._off
        idx = bytes(self._mv[start:]).find(b'\x00')
        if idx == -1:
            raise EOFError("Missing cstring terminator")
        end = start + idx
        s = bytes(self._mv[start:end]).decode('utf-8')
        self._off = end + 1
        return s

    def tell(self) -> int:
        return self._off

    def seek(self, off: int):
        if off < 0 or off > self._len:
            raise ValueError("seek out of range")
        self._off = off


def _unmarshal_document(reader: _Reader) -> dict:
    start = reader.tell()
    size_bytes = reader.read(4)
    (total_size,) = struct.unpack('<i', size_bytes)
    res = {}
    end_pos = start + total_size
    while True:
        if reader.tell() >= end_pos:
            break
        t = reader.read_byte()
        if t == 0:
            break
        key = reader.read_cstring()
        if t == _TYPE_DOUBLE:
            (val,) = struct.unpack('<d', reader.read(8))
        elif t == _TYPE_STRING:
            (length,) = struct.unpack('<i', reader.read(4))
            if length <= 0:
                raise ValueError("Invalid string length")
            sval = reader.read(length)
            if sval[-1] != 0:
                raise EOFError("String not null-terminated")
            val = sval[:-1].decode('utf-8')
        elif t == _TYPE_DOCUMENT:
            val = _unmarshal_document(reader)
        elif t == _TYPE_ARRAY:
            arr_doc = _unmarshal_document(reader)
            items = []
            for i in range(len(arr_doc)):
                items.append(arr_doc[str(i)])
            val = items
        elif t == _TYPE_BINARY:
            (length,) = struct.unpack('<i', reader.read(4))
            reader.read_byte()
            bval = reader.read(length)
            val = bytes(bval)
        elif t == _TYPE_BOOLEAN:
            b = reader.read_byte()
            if b not in (0, 1):
                raise ValueError("Invalid boolean value")
            val = bool(b)
        elif t == _TYPE_UTC_DATETIME:
            (ms,) = struct.unpack('<q', reader.read(8))
            val = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
        elif t == _TYPE_NULL:
            val = None
        elif t == _TYPE_INT32:
            (ival,) = struct.unpack('<i', reader.read(4))
            val = int(ival)
        elif t == _TYPE_INT64:
            (ival,) = struct.unpack('<q', reader.read(8))
            val = int(ival)
        else:
            raise TypeError(f"Unsupported BSON type 0x{t:02x}")
        res[key] = val
    return res


def unmarshal(data: bytes) -> dict:
    """
    Unmarshal BSON bytes -> Python dict.
    Accepts bytes-like (bytes, bytearray, memoryview).
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("unmarshal expects bytes-like object")
    b = bytes(data)
    reader = _Reader(b)
    return _unmarshal_document(reader)
