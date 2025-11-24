import struct
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple, Union

class BsonError(ValueError):
    pass

class MapperConfigError(ValueError):
    pass

# marshal errors
class BsonMarshalError(BsonError):
    pass

class BsonUnsupportedObjectError(BsonMarshalError):
    pass

class BsonUnsupportedKeyError(BsonMarshalError):
    pass

class BsonKeyWithZeroByteError(BsonUnsupportedKeyError):
    pass

class BsonInputTooBigError(BsonMarshalError):
    pass

class BsonBinaryTooBigError(BsonInputTooBigError):
    pass

class BsonIntegerTooBigError(BsonInputTooBigError):
    pass

class BsonStringTooBigError(BsonInputTooBigError):
    pass

class BsonDocumentTooBigError(BsonInputTooBigError):
    pass

class BsonCycleDetectedError(BsonMarshalError):
    pass


class BsonUnmarshalError(BsonError):
    pass

class BsonBrokenDataError(BsonUnmarshalError):
    pass

class BsonIncorrectSizeError(BsonBrokenDataError):
    pass

class BsonTooManyDataError(BsonBrokenDataError):
    pass

class BsonNotEnoughDataError(BsonBrokenDataError):
    pass

class BsonInvalidElementTypeError(BsonBrokenDataError):
    pass

class BsonInvalidStringError(BsonBrokenDataError):
    pass

class BsonStringSizeError(BsonBrokenDataError):
    pass

class BsonInconsistentStringSizeError(BsonBrokenDataError):
    pass

class BsonBadStringDataError(BsonBrokenDataError):
    pass

class BsonBadKeyDataError(BsonBrokenDataError):
    pass

class BsonRepeatedKeyDataError(BsonBrokenDataError):
    pass

class BsonInvalidBinarySubtypeError(BsonBrokenDataError):
    pass

class BsonBadArrayIndexError(BsonBrokenDataError):
    pass

_MAX_INT32 = 0x7FFFFFFF
_MIN_INT32 = -0x80000000
_MAX_INT64 = 0x7FFFFFFFFFFFFFFF
_MIN_INT64 = -0x8000000000000000

_E_DOUBLE = 0x01
_E_STRING = 0x02
_E_DOCUMENT = 0x03
_E_ARRAY = 0x04
_E_BINARY = 0x05
_E_BOOLEAN = 0x08
_E_UTC_DATETIME = 0x09
_E_NULL = 0x0A
_E_INT32 = 0x10
_E_INT64 = 0x12
_BINARY_SUBTYPE_GENERIC = 0x00

def _encode_cstring(s: str) -> bytes:
    b = s.encode('utf-8')
    if b.find(b'\x00') != -1:
        raise BsonKeyWithZeroByteError(f"Key contains NUL byte: {s!r}")
    return b + b'\x00'

def _encode_string_value(s: str) -> bytes:
    b = s.encode('utf-8')
    length = len(b) + 1
    if length > _MAX_INT32:
        raise BsonStringTooBigError("String value too big")
    return struct.pack('<i', length) + b + b'\x00'

def _encode_binary(bdata: bytes) -> bytes:
    length = len(bdata)
    if length > _MAX_INT32:
        raise BsonBinaryTooBigError("Binary data too big")
    return struct.pack('<i', length) + struct.pack('B', _BINARY_SUBTYPE_GENERIC) + bdata

def _encode_element(key: str, value: Any, seen: set) -> bytes:
    name = _encode_cstring(key)
    if isinstance(value, float):
        payload = struct.pack('<d', value)
        return bytes([_E_DOUBLE]) + name + payload
    if isinstance(value, str):
        payload = _encode_string_value(value)
        return bytes([_E_STRING]) + name + payload
    if isinstance(value, dict):
        payload = _encode_document(value, seen)
        return bytes([_E_DOCUMENT]) + name + payload
    if isinstance(value, (list, tuple)):
        payload = _encode_array(value, seen)
        return bytes([_E_ARRAY]) + name + payload
    if isinstance(value, (bytes, bytearray)):
        payload = _encode_binary(bytes(value))
        return bytes([_E_BINARY]) + name + payload
    if isinstance(value, bool):
        payload = b'\x01' if value else b'\x00'
        return bytes([_E_BOOLEAN]) + name + payload
    if value is None:
        return bytes([_E_NULL]) + name
    if isinstance(value, int):
        if _MIN_INT32 <= value <= _MAX_INT32:
            payload = struct.pack('<i', value)
            return bytes([_E_INT32]) + name + payload
        if _MIN_INT64 <= value <= _MAX_INT64:
            payload = struct.pack('<q', value)
            return bytes([_E_INT64]) + name + payload
        raise BsonIntegerTooBigError("Integer out of 64-bit range")
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise BsonUnsupportedObjectError("datetime must have tzinfo")
        ts = value.astimezone(timezone.utc).timestamp()
        ms = int(ts * 1000)
        payload = struct.pack('<q', ms)
        return bytes([_E_UTC_DATETIME]) + name + payload
    raise BsonUnsupportedObjectError(f"Unsupported object type: {type(value)}")

def _encode_document(doc: Dict[str, Any], seen: set) -> bytes:
    if not isinstance(doc, dict):
        raise BsonUnsupportedObjectError("Document must be dict")

    doc_id = id(doc)
    if doc_id in seen:
        raise BsonCycleDetectedError("Cycle detected in document")

    for k in doc.keys():
        if not isinstance(k, str):
            raise BsonUnsupportedKeyError("Non-string key in document")
        if '\x00' in k:
            raise BsonKeyWithZeroByteError("Key contains NUL byte")

    for v in doc.values():
        if isinstance(v, (dict, list, tuple, str, bytes, bytearray,
                          bool, type(None), int, float, datetime)):
            continue
        raise BsonUnsupportedObjectError(f"Unsupported object type: {type(v)}")

    seen.add(doc_id)

    try:
        parts = []
        for key in sorted(doc.keys()):
            value = doc[key]
            if isinstance(value, dict):
                pass
            parts.append(_encode_element(key, value, seen))
            current_len = 4 + sum(len(p) for p in parts) + 1
            if current_len > _MAX_INT32:
                raise BsonDocumentTooBigError("Document size exceeded int32 limit")
        body = b''.join(parts) + b'\x00'
        total_len = 4 + len(body)
        if total_len > _MAX_INT32:
            raise BsonDocumentTooBigError("Document size exceeded int32 limit")
        return struct.pack('<i', total_len) + body
    finally:
        seen.remove(doc_id)

def _encode_array(arr: Union[List[Any], Tuple[Any, ...]], seen: set) -> bytes:
    if id(arr) in seen:
        raise BsonCycleDetectedError("Cycle detected in array")
    seen.add(id(arr))
    try:
        parts = []
        idx = 0
        for item in arr:
            key = str(idx)
            parts.append(_encode_element(key, item, seen))
            idx += 1
            current_len = 4 + sum(len(p) for p in parts) + 1
            if current_len > _MAX_INT32:
                raise BsonDocumentTooBigError("Array/document size exceeded int32 limit")
        body = b''.join(parts) + b'\x00'
        total_len = 4 + len(body)
        if total_len > _MAX_INT32:
            raise BsonDocumentTooBigError("Array/document size exceeded int32 limit")
        return struct.pack('<i', total_len) + body
    finally:
        seen.remove(id(arr))

def marshal(data: Dict[str, Any]) -> bytes:
    """
    Serialize the Python dict to BSON bytes according to the assignment.
    Raises appropriate Bson* exceptions on invalid input.
    """
    if not isinstance(data, dict):
        raise BsonUnsupportedObjectError("Top-level object must be dict")
    return _encode_document(data, seen=set())

class _Reader:
    def __init__(self, data: Union[bytes, bytearray, memoryview]):
        self._buf = bytes(data)
        self._len = len(self._buf)
        self._pos = 0

    def remaining(self) -> int:
        return self._len - self._pos

    def read(self, n: int) -> bytes:
        if n < 0:
            raise BsonBrokenDataError("Negative read length")
        if self._pos + n > self._len:
            raise BsonNotEnoughDataError("Not enough data to read")
        r = self._buf[self._pos:self._pos+n]
        self._pos += n
        return r

    def read_byte(self) -> int:
        return self.read(1)[0]

    def read_int32(self) -> int:
        b = self.read(4)
        return struct.unpack('<i', b)[0]

    def read_int64(self) -> int:
        b = self.read(8)
        return struct.unpack('<q', b)[0]

    def tell(self) -> int:
        return self._pos

def _read_cstring(r: _Reader) -> str:
    # read until 0x00
    start = r.tell()
    # find next zero
    buf = r._buf
    end = buf.find(b'\x00', start)
    if end == -1:
        raise BsonBadKeyDataError("CString missing terminating NUL")
    sbytes = buf[start:end]
    # advance position past null
    r._pos = end + 1
    try:
        return sbytes.decode('utf-8')
    except Exception as e:
        raise BsonBadKeyDataError("Bad UTF-8 in key") from e

def _read_string_value(r: _Reader) -> str:
    length = r.read_int32()
    if length <= 0:
        raise BsonStringSizeError("Non-positive string length")
    if length - 1 > r.remaining():
        raise BsonNotEnoughDataError("Not enough data for string bytes")
    sbytes = r.read(length - 1)
    term = r.read_byte()
    if term != 0:
        raise BsonInconsistentStringSizeError("String not terminated with NUL as expected")
    try:
        return sbytes.decode('utf-8')
    except Exception as e:
        raise BsonBadStringDataError("Invalid UTF-8 in string") from e

def _read_document(r: _Reader, end_pos: int = None) -> Dict[str, Any]:
    # read int32 length
    start_pos = r.tell()
    total_len = r.read_int32()
    if total_len < 5:
        raise BsonIncorrentSizeError("Document size too small")
    doc_end = start_pos + total_len
    if doc_end > r._len:
        raise BsonNotEnoughDataError("Document size beyond available data")
    result = {}
    keys_seen = set()
    while r.tell() < doc_end - 1:
        etype = r.read_byte()
        key = _read_cstring(r)
        if key in keys_seen:
            raise BsonRepeatedKeyDataError(f"Repeated key: {key!r}")
        keys_seen.add(key)
        # read payload by type
        if etype == _E_DOUBLE:
            raw = r.read(8)
            val = struct.unpack('<d', raw)[0]
        elif etype == _E_STRING:
            val = _read_string_value(r)
        elif etype == _E_DOCUMENT:
            # recursively read embedded document: it begins with int32 and we must ensure it sits within doc_end
            # We let _read_document consume the length bytes itself
            val = _read_document(r)
        elif etype == _E_ARRAY:
            # read as document with numeric keys -> convert to list
            subdoc = _read_document(r)
            # convert keys "0","1",... sorted by numeric value
            arr = []
            # ensure keys are numeric and contiguous starting at 0? We'll accept numeric ascending, missing indexes -> error
            # Check keys
            numeric_keys = []
            for k in subdoc.keys():
                if not k.isdigit():
                    raise BsonBadArrayIndexError("Array index is not numeric")
                numeric_keys.append(int(k))
            # ensure no duplicates done earlier
            numeric_keys_sorted = sorted(numeric_keys)
            # ensure they form 0..n-1
            if numeric_keys_sorted and numeric_keys_sorted[0] != 0:
                raise BsonBadArrayIndexError("Array index does not start at 0")
            for idx,i in enumerate(numeric_keys_sorted):
                if i != idx:
                    raise BsonBadArrayIndexError("Array indices are not contiguous increasing from 0")
            # now build list in numeric order
            for i in range(len(numeric_keys_sorted)):
                arr.append(subdoc[str(i)])
            val = arr
        elif etype == _E_BINARY:
            blen = r.read_int32()
            subtype = r.read_byte()
            if subtype != _BINARY_SUBTYPE_GENERIC:
                # per spec we only accept generic subtype 0
                raise BsonInvalidBinarySubtypeError(f"Unsupported binary subtype: {subtype}")
            if blen > r.remaining():
                raise BsonNotEnoughDataError("Not enough data for binary")
            val = r.read(blen)
        elif etype == _E_BOOLEAN:
            b = r.read_byte()
            if b == 0:
                val = False
            elif b == 1:
                val = True
            else:
                raise BsonBadStringDataError("Boolean value invalid")
        elif etype == _E_UTC_DATETIME:
            ms = r.read_int64()
            # create datetime in UTC (aware)
            val = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
        elif etype == _E_NULL:
            val = None
        elif etype == _E_INT32:
            val = r.read_int32()
        elif etype == _E_INT64:
            val = r.read_int64()
        else:
            # unsupported element type for our implementation
            raise BsonInvalidElementTypeError(f"Unsupported element type: 0x{etype:02x}")
        result[key] = val
    # check terminating 0x00
    term = r.read_byte()
    if term != 0:
        raise BsonTooManyDataError("Document not properly terminated")
    # verify we consumed exactly total_len bytes
    if r.tell() != doc_end:
        raise BsonIncorrentSizeError("Document length inconsistency")
    return result

def unmarshal(data: Union[bytes, bytearray, memoryview]) -> Dict[str, Any]:
    """
    Deserialize BSON bytes (or bytes-like) to Python dict according to assignment.
    Raises BsonUnmarshalError on broken/unsupported input.
    """
    r = _Reader(data)
    doc = _read_document(r)
    # ensure no extra bytes
    if r.remaining() != 0:
        raise BsonTooManyDataError("Extra bytes after top-level document")
    return doc

# Optionally: convenience __all__
__all__ = [
    'marshal', 'unmarshal',
    # exceptions
    'BsonError', 'BsonMarshalError', 'BsonUnmarshalError'
]
