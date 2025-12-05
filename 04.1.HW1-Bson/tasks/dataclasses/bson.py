# bson.py
# Implementation for tasks 1-3 of the BSON homework.
# Provides:
#   - marshal(data: dict) -> bytes
#   - unmarshal(data: bytes or file-like) -> dict
# Exceptions defined at top of file (inherit from ValueError as tests expect).

from __future__ import annotations
import struct
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

# ----------------------------
# Exceptions (inherit from ValueError)
# ----------------------------
class BsonError(ValueError):
    pass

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

class BsonBadArrayIndexError(BsonBrokenDataError):
    pass

class BsonInvalidBinarySubtypeError(BsonBrokenDataError):
    pass

# ----------------------------
# BSON type codes used (subset)
# ----------------------------
TYPE_DOUBLE = 0x01
TYPE_STRING = 0x02
TYPE_DOCUMENT = 0x03
TYPE_ARRAY = 0x04
TYPE_BINARY = 0x05
TYPE_UNDEFINED = 0x06
TYPE_OBJECTID = 0x07
TYPE_BOOLEAN = 0x08
TYPE_UTC_DATETIME = 0x09
TYPE_NULL = 0x0A
TYPE_REGEX = 0x0B
TYPE_DBPOINTER = 0x0C
TYPE_JAVASCRIPT = 0x0D
TYPE_SYMBOL = 0x0E
TYPE_JAVASCRIPT_WITH_SCOPE = 0x0F
TYPE_INT32 = 0x10
TYPE_TIMESTAMP = 0x11
TYPE_INT64 = 0x12
TYPE_DECIMAL128 = 0x13
TYPE_MINKEY = 0xFF
TYPE_MAXKEY = 0x7F

# ----------------------------
# Limits
# ----------------------------
INT32_MIN = -2**31
INT32_MAX = 2**31 - 1
INT64_MIN = -2**63
INT64_MAX = 2**63 - 1

# we use int32 limits for element sizes
MAX_INT32 = INT32_MAX

# ----------------------------
# Helpers
# ----------------------------
def _pack_int32(n: int) -> bytes:
    return struct.pack("<i", int(n))

def _pack_int64(n: int) -> bytes:
    return struct.pack("<q", int(n))

def _pack_double(f: float) -> bytes:
    return struct.pack("<d", float(f))

def _ensure_utf8_bytes(s: str) -> bytes:
    return s.encode("utf-8")

# ----------------------------
# Marshal (serialization)
# ----------------------------
class _Writer:
    def __init__(self):
        self.buf = io.BytesIO()

    def write(self, b: bytes) -> None:
        self.buf.write(b)

    def tell(self) -> int:
        return self.buf.tell()

    def getvalue(self) -> bytes:
        return self.buf.getvalue()

def _serialize_cstring(key: str) -> bytes:
    b = _ensure_utf8_bytes(key)
    if b.find(b'\x00') != -1:
        raise BsonKeyWithZeroByteError("Key contains zero byte")
    return b + b'\x00'

def _serialize_string_value(s: str) -> bytes:
    b = _ensure_utf8_bytes(s)
    length = len(b) + 1  # include null terminator
    if length > MAX_INT32:
        raise BsonStringTooBigError("String too big for int32 length")
    return _pack_int32(length) + b + b'\x00'

def _serialize_binary_value(data: bytes, subtype: int = 0) -> bytes:
    ln = len(data)
    if ln > MAX_INT32:
        raise BsonBinaryTooBigError("Binary too big")
    if not (0 <= subtype <= 255):
        raise BsonInvalidBinarySubtypeError("Invalid binary subtype")
    return _pack_int32(ln) + struct.pack("B", subtype) + data

def _serialize_datetime_value(dt: datetime) -> bytes:
    # convert to UTC ms
    if dt.tzinfo is None:
        # treat naive as UTC per problem text possibility
        dt_utc = dt.replace(tzinfo=timezone.utc)
    else:
        dt_utc = dt.astimezone(timezone.utc)
    ms = int(dt_utc.timestamp() * 1000)
    if ms < INT64_MIN or ms > INT64_MAX:
        raise BsonIntegerTooBigError("datetime out of int64 range")
    return _pack_int64(ms)

def _serialize_element(key: str, value: Any, writer: _Writer, seen: set) -> None:
    # key checks (we assume per-document checks for non-string keys done earlier)
    if not isinstance(key, str):
        raise BsonUnsupportedKeyError("Non-string key")
    kb = _ensure_utf8_bytes(key)
    if b'\x00' in kb:
        raise BsonKeyWithZeroByteError("Key contains zero byte")

    # choose type and payload
    if isinstance(value, float):
        t = TYPE_DOUBLE
        payload = _pack_double(value)
    elif isinstance(value, str):
        t = TYPE_STRING
        payload = _serialize_string_value(value)
    elif value is None:
        t = TYPE_NULL
        payload = b''
    elif isinstance(value, bool):
        t = TYPE_BOOLEAN
        payload = b'\x01' if value else b'\x00'
    elif isinstance(value, (bytes, bytearray)):
        t = TYPE_BINARY
        payload = _serialize_binary_value(bytes(value), 0)
    elif isinstance(value, dict):
        t = TYPE_DOCUMENT
        payload = _serialize_document(value, seen)
    elif isinstance(value, (list, tuple)):
        t = TYPE_ARRAY
        payload = _serialize_array(value, seen)
    elif isinstance(value, int):
        if INT32_MIN <= value <= INT32_MAX:
            t = TYPE_INT32
            payload = _pack_int32(value)
        elif INT64_MIN <= value <= INT64_MAX:
            t = TYPE_INT64
            payload = _pack_int64(value)
        else:
            raise BsonIntegerTooBigError("Integer out of 64-bit range")
    elif isinstance(value, datetime):
        t = TYPE_UTC_DATETIME
        payload = _serialize_datetime_value(value)
    else:
        raise BsonUnsupportedObjectError(f"Unsupported type for value: {type(value)} (key={key})")

    # write element
    writer.write(struct.pack("B", t))
    writer.write(kb + b'\x00')
    writer.write(payload)

def _serialize_document(doc: Dict[str, Any], seen: set) -> bytes:
    if not isinstance(doc, dict):
        raise BsonUnsupportedObjectError("Top-level object must be dict")
    # per spec: first, per-document checks (non-string keys and zero-byte keys) before recursive processing
    for k in doc.keys():
        if not isinstance(k, str):
            raise BsonUnsupportedKeyError("Non-string key in document")
        if '\x00' in k:
            raise BsonKeyWithZeroByteError("Key contains zero byte")

    doc_id = id(doc)
    if doc_id in seen:
        raise BsonCycleDetectedError("Cycle detected")
    seen.add(doc_id)
    try:
        w = _Writer()
        # serialize elements in lexicographic order of keys
        for k in sorted(doc.keys()):
            v = doc[k]
            _serialize_element(k, v, w, seen)
            # after each element, check document size overflow (BsonDocumentTooBigError)
            if w.tell() > MAX_INT32:
                # element caused overflow
                raise BsonDocumentTooBigError("Document too big while serializing")
        # terminator
        w.write(b'\x00')
        body = w.getvalue()
        size = len(body) + 4
        if size > MAX_INT32:
            raise BsonDocumentTooBigError("Document size exceeds int32")
        return _pack_int32(size) + body
    finally:
        seen.remove(doc_id)

def _serialize_array(arr: List[Any], seen: set) -> bytes:
    if not isinstance(arr, (list, tuple)):
        raise BsonUnsupportedObjectError("Array must be list or tuple")
    w = _Writer()
    for i, v in enumerate(arr):
        key = str(i)
        _serialize_element(key, v, w, seen)
        if w.tell() > MAX_INT32:
            raise BsonDocumentTooBigError("Array/document too big")
    w.write(b'\x00')
    body = w.getvalue()
    size = len(body) + 4
    if size > MAX_INT32:
        raise BsonDocumentTooBigError("Array size exceeds int32")
    return _pack_int32(size) + body

def marshal(obj: Dict[str, Any]) -> bytes:
    """
    Serialize top-level dict to BSON bytes according to assignment.
    """
    if not isinstance(obj, dict):
        raise BsonUnsupportedObjectError("Top-level object must be dict")
    seen = set()
    return _serialize_document(obj, seen)

# ----------------------------
# Unmarshal (deserialization)
# ----------------------------
class _Reader:
    def __init__(self, src: bytes | bytearray | io.BytesIO):
        if isinstance(src, (bytes, bytearray)):
            self.buf = io.BytesIO(bytes(src))
        elif hasattr(src, "read"):
            data = src.read()
            if not isinstance(data, (bytes, bytearray)):
                data = bytes(data)
            self.buf = io.BytesIO(data)
        else:
            raise TypeError("src must be bytes or file-like")
        self.data = self.buf.getvalue()
        self.length = len(self.data)

    def tell(self) -> int:
        return self.buf.tell()

    def read(self, n: int) -> bytes:
        b = self.buf.read(n)
        if len(b) != n:
            raise BsonNotEnoughDataError("Not enough data")
        return b

    def remaining(self) -> int:
        return self.length - self.tell()

    def read_until_null(self) -> bytes:
        parts = []
        while True:
            b = self.buf.read(1)
            if len(b) == 0:
                raise BsonBrokenDataError("Unexpected EOF while reading cstring")
            if b == b'\x00':
                break
            parts.append(b)
        return b''.join(parts)

def _read_cstring(reader: _Reader) -> str:
    raw = reader.read_until_null()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise BsonBadKeyDataError("Key not valid UTF-8")

def _read_string(reader: _Reader, doc_end: int) -> str:
    size_bytes = reader.read(4)
    (length,) = struct.unpack("<i", size_bytes)
    if length <= 0:
        raise BsonStringSizeError("Invalid string length")
    # ensure the declared string bytes fall within current document bounds
    cur_pos = reader.tell()
    if cur_pos + length > doc_end:
        raise BsonInconsistentStringSizeError("String bytes extend beyond enclosing document")
    sbytes = reader.read(length)
    if len(sbytes) != length:
        raise BsonNotEnoughDataError("Not enough data for string")
    if sbytes[-1:] != b'\x00':
        raise BsonBrokenDataError("String not null-terminated")
    raw = sbytes[:-1]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise BsonBadStringDataError("String not valid UTF-8")

def _read_binary(reader: _Reader, doc_end: int) -> Tuple[int, bytes]:
    size_bytes = reader.read(4)
    (length,) = struct.unpack("<i", size_bytes)
    if length < 0:
        raise BsonBrokenDataError("Negative binary length")
    subtype_b = reader.read(1)
    if len(subtype_b) != 1:
        raise BsonBrokenDataError("Missing binary subtype")
    subtype = subtype_b[0]
    # Special handling for subtype 2 (old format): spec: int32 length2 then that many bytes
    if subtype == 2:
        # length here is total length of inner binary; the next 4 bytes are length of real data
        if reader.tell() + length > doc_end:
            raise BsonInconsistentStringSizeError("Binary extends beyond enclosing document")
        # read inner length
        inner_len_bytes = reader.read(4)
        (inner_len,) = struct.unpack("<i", inner_len_bytes)
        if inner_len < 0:
            raise BsonInvalidBinarySubtypeError("Invalid inner length for subtype 2")
        # remaining bytes count should be inner_len
        data = reader.read(inner_len)
        if len(data) != inner_len:
            raise BsonNotEnoughDataError("Not enough data for binary subtype 2")
        # we could validate that inner_len + 4 == length, else raise
        if 4 + inner_len != length:
            raise BsonInvalidBinarySubtypeError("Inconsistent length for binary subtype 2")
        return subtype, data
    else:
        # normal binary
        if reader.tell() + length > doc_end:
            raise BsonInconsistentStringSizeError("Binary extends beyond enclosing document")
        data = reader.read(length)
        if len(data) != length:
            raise BsonNotEnoughDataError("Not enough data for binary")
        # subtype accepted (we only serialize subtype 0); but deserialization: accept any 0..255
        return subtype, data

def _skip_element_value(reader: _Reader, elem_type: int, doc_end: int) -> None:
    # used to validate internal structure and skip unknown element types
    # raise appropriate errors if invalid structure found
    if elem_type == TYPE_DOUBLE:
        reader.read(8)
    elif elem_type == TYPE_STRING:
        size_bytes = reader.read(4)
        (length,) = struct.unpack("<i", size_bytes)
        if length <= 0:
            raise BsonStringSizeError("Invalid string length")
        if reader.tell() + length > doc_end:
            raise BsonInconsistentStringSizeError("String extends beyond enclosing document")
        reader.read(length)
    elif elem_type in (TYPE_DOCUMENT, TYPE_ARRAY):
        # read nested size and skip entire nested document
        size_bytes = reader.read(4)
        (size,) = struct.unpack("<i", size_bytes)
        if size < 5:
            raise BsonIncorrectSizeError("Nested document size too small")
        if reader.tell() + (size - 4) > doc_end:
            raise BsonInconsistentStringSizeError("Nested document extends beyond enclosing document")
        # skip remainder of nested doc
        reader.read(size - 4)
    elif elem_type == TYPE_BINARY:
        size_bytes = reader.read(4)
        (length,) = struct.unpack("<i", size_bytes)
        if length < 0:
            raise BsonBrokenDataError("Negative binary length")
        subtype_b = reader.read(1)
        if len(subtype_b) != 1:
            raise BsonBrokenDataError("Binary subtype missing")
        subtype = subtype_b[0]
        if subtype == 2:
            # ensure length fits
            if reader.tell() + length > doc_end:
                raise BsonInconsistentStringSizeError("Binary extends beyond enclosing document")
            inner_len_bytes = reader.read(4)
            (inner_len,) = struct.unpack("<i", inner_len_bytes)
            if inner_len < 0:
                raise BsonInvalidBinarySubtypeError("Invalid inner length for subtype 2")
            if reader.tell() + inner_len > doc_end:
                raise BsonInconsistentStringSizeError("Binary inner extends beyond enclosing document")
            reader.read(inner_len)
            # check consistency
            if 4 + inner_len != length:
                raise BsonInvalidBinarySubtypeError("Invalid binary subtype 2 length header")
        else:
            if reader.tell() + length > doc_end:
                raise BsonInconsistentStringSizeError("Binary extends beyond enclosing document")
            reader.read(length)
    elif elem_type == TYPE_UNDEFINED:
        # no data
        pass
    elif elem_type == TYPE_OBJECTID:
        reader.read(12)
    elif elem_type == TYPE_BOOLEAN:
        reader.read(1)
    elif elem_type == TYPE_UTC_DATETIME:
        reader.read(8)
    elif elem_type == TYPE_NULL:
        pass
    elif elem_type == TYPE_REGEX:
        # two cstrings
        reader.read_until_null()
        reader.read_until_null()
    elif elem_type == TYPE_DBPOINTER:
        # string + 12 bytes
        size_bytes = reader.read(4)
        (length,) = struct.unpack("<i", size_bytes)
        if length <= 0:
            raise BsonStringSizeError("Invalid dbpointer string length")
        reader.read(length)
        reader.read(12)
    elif elem_type == TYPE_JAVASCRIPT:
        size_bytes = reader.read(4)
        (length,) = struct.unpack("<i", size_bytes)
        if length <= 0:
            raise BsonStringSizeError("Invalid js code length")
        if reader.tell() + length > doc_end:
            raise BsonInconsistentStringSizeError("JS code extends beyond enclosing document")
        reader.read(length)
    elif elem_type == TYPE_SYMBOL:
        size_bytes = reader.read(4)
        (length,) = struct.unpack("<i", size_bytes)
        if length <= 0:
            raise BsonStringSizeError("Invalid symbol length")
        if reader.tell() + length > doc_end:
            raise BsonInconsistentStringSizeError("Symbol extends beyond enclosing document")
        reader.read(length)
    elif elem_type == TYPE_JAVASCRIPT_WITH_SCOPE:
        # int32: total size, then string code and document
        size_bytes = reader.read(4)
        (size,) = struct.unpack("<i", size_bytes)
        if size < 14:
            raise BsonIncorrectSizeError("JS with scope size too small")
        if reader.tell() + (size - 4) > doc_end:
            raise BsonInconsistentStringSizeError("JS with scope extends beyond enclosing document")
        reader.read(size - 4)
    elif elem_type == TYPE_INT32:
        reader.read(4)
    elif elem_type == TYPE_TIMESTAMP:
        reader.read(8)
    elif elem_type == TYPE_INT64:
        reader.read(8)
    elif elem_type == TYPE_DECIMAL128:
        reader.read(16)
    elif elem_type == TYPE_MINKEY or elem_type == TYPE_MAXKEY:
        pass
    else:
        # unknown element type -> cannot validate
        raise BsonInvalidElementTypeError(f"Unknown element type {elem_type}")

def _read_document(reader: _Reader) -> Dict[str, Any]:
    # Read size header
    start = reader.tell()
    # need at least 4 bytes
    if reader.remaining() < 4:
        raise BsonBrokenDataError("Not enough bytes for document size")
    size_bytes = reader.read(4)
    (size,) = struct.unpack("<i", size_bytes)
    if size < 5:
        raise BsonIncorrectSizeError("Document size impossible small")
    end_pos = start + size
    # check sizes relative to provided data
    total_len = reader.length
    if size < total_len and end_pos < total_len:
        # declared size smaller than provided data length -> BsonTooManyDataError (but only if declared size < provided length)
        # However the spec in the task wants: compare with provided data length: if declared size < provided bytes -> TooManyData
        # We'll compute as follows: if declared size < total_len -> TooManyDataError
        # But if the provided buffer contains only the document (exact length), then size == total_len; otherwise it's too small
        # The task's statement: "равен ли он размеру поданных данных. Если меньше - это BsonTooManyDataError, если больше - это BsonNotEnoughDataError."
        # Interpreting that: if declared size < available bytes -> TooManyDataError; if declared size > available bytes -> NotEnoughDataError.
        # So check
        if size < total_len:
            # But to be precise, if the buffer may include exactly the document plus trailing bytes; tests expect TooManyDataError in this case.
            raise BsonTooManyDataError("Declared size smaller than provided buffer length")
    if size > total_len:
        raise BsonNotEnoughDataError("Declared size larger than provided buffer length")

    doc: Dict[str, Any] = {}
    keys_seen = set()
    # parse elements until terminator
    while True:
        cur = reader.tell()
        if cur >= end_pos:
            raise BsonBrokenDataError("Document missing terminating null")
        type_b = reader.read(1)
        t = type_b[0]
        if t == 0:
            # terminator
            break
        key = _read_cstring(reader)
        if key in keys_seen:
            raise BsonRepeatedKeyDataError("Duplicate key: " + key)
        keys_seen.add(key)
        # read value depending on type
        if t == TYPE_DOUBLE:
            raw = reader.read(8)
            (val,) = struct.unpack("<d", raw)
            doc[key] = val
        elif t == TYPE_STRING:
            val = _read_string(reader, end_pos)
            doc[key] = val
        elif t == TYPE_DOCUMENT:
            # nested doc -> recursively parse (start pos will move)
            nested = _read_document(reader)
            doc[key] = nested
        elif t == TYPE_ARRAY:
            nested_doc = _read_document(reader)
            # nested_doc is a dict with string keys "0","1",...
            items = {}
            max_idx = -1
            for k_nested, v_nested in nested_doc.items():
                if not k_nested.isdigit():
                    raise BsonBadArrayIndexError("Non-numeric array index")
                # check leading zero: "0" ok, "00" invalid
                if k_nested != "0" and k_nested.startswith("0"):
                    raise BsonBadArrayIndexError("Leading zero in array index")
                idx = int(k_nested)
                items[idx] = v_nested
                if idx > max_idx:
                    max_idx = idx
            # fill holes with None
            if max_idx == -1:
                arr = []
            else:
                arr = [None] * (max_idx + 1)
                for idx, val in items.items():
                    arr[idx] = val
            doc[key] = arr
        elif t == TYPE_BINARY:
            subtype, data = _read_binary(reader, end_pos)
            # at deserialization we always turn to bytes per assignment
            doc[key] = bytes(data)
        elif t == TYPE_UNDEFINED:
            # legacy, skip and don't store
            # validate structure - nothing to read
            pass
        elif t == TYPE_OBJECTID:
            raw = reader.read(12)
            # we don't store unsupported types
            # but we validated structure by reading 12 bytes
            pass
        elif t == TYPE_BOOLEAN:
            b = reader.read(1)
            if b not in (b'\x00', b'\x01'):
                # per task 2 we assume only 0 or 1; but here treat nonzero as True
                val = (b != b'\x00')
            else:
                val = (b == b'\x01')
            doc[key] = val
        elif t == TYPE_UTC_DATETIME:
            raw = reader.read(8)
            (ms,) = struct.unpack("<q", raw)
            dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
            doc[key] = dt
        elif t == TYPE_NULL:
            doc[key] = None
        elif t == TYPE_REGEX:
            # validate two cstrings
            reader.read_until_null()
            reader.read_until_null()
            # skip storing
        elif t == TYPE_DBPOINTER:
            # validate string + 12 bytes
            s = _read_string(reader, end_pos)
            reader.read(12)
            # skip storing
        elif t == TYPE_JAVASCRIPT:
            # string code
            reader.read(4)  # size
            # re-parse string properly via helper? to keep validation: use skip helper
            # easier: use skip helper to validate
            # reset pointer back by 4 and use skip helper
            reader.buf.seek(reader.tell() - 4)
            _skip_element_value(reader, t, end_pos)
        elif t == TYPE_SYMBOL:
            _skip_element_value(reader, t, end_pos)
        elif t == TYPE_JAVASCRIPT_WITH_SCOPE:
            # requires reading total size and nested string and document; use skip helper
            _skip_element_value(reader, t, end_pos)
        elif t == TYPE_INT32:
            raw = reader.read(4)
            (iv,) = struct.unpack("<i", raw)
            doc[key] = iv
        elif t == TYPE_TIMESTAMP:
            reader.read(8)
            # skip storing
        elif t == TYPE_INT64:
            raw = reader.read(8)
            (iv,) = struct.unpack("<q", raw)
            doc[key] = iv
        elif t == TYPE_DECIMAL128:
            reader.read(16)
            # skip storing
        elif t == TYPE_MINKEY or t == TYPE_MAXKEY:
            # no data
            pass
        else:
            # element type not described in spec -> BsonInvalidElementTypeError
            # per task: if type described in BSON but not generated by us, we should read and validate internal structure but not store it.
            # If element type is unknown (not in spec) -> BsonInvalidElementTypeError
            # We treat unknown t as invalid element type
            # But many codes fall into "known but unsupported": we attempt to validate and skip using helper
            try:
                _skip_element_value(reader, t, end_pos)
            except BsonInvalidElementTypeError:
                raise
            except BsonError:
                # propagate other parse errors
                raise
            # do not store value
            continue

        # after reading element, ensure we did not overrun document
        if reader.tell() > end_pos:
            raise BsonBrokenDataError("Document exceeded declared size")

    # ensure exactly at end_pos
    if reader.tell() != end_pos:
        # Maybe there are trailing bytes between terminator and declared end -> it's broken
        raise BsonBrokenDataError("Document length mismatch after parsing")
    return doc

def unmarshal(data: bytes | io.BytesIO) -> Dict[str, Any]:
    """
    Deserialize bytes (or file-like) containing exactly one BSON document.
    Performs checks per Task 3: presence of 4-byte size, size bounds, size vs provided data, etc.
    """
    reader = _Reader(data)
    # Before parsing document, we need to check declared size against provided data length
    # But _read_document already performs these checks (it compares declared size to reader.length).
    # However tests expect specific exceptions according to relationships — we ensured _read_document raises them.
    return _read_document(reader)

# End of file
