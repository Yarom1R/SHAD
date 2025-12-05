from __future__ import annotations
import struct
from collections import namedtuple
from dataclasses import is_dataclass, fields as dataclass_fields
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import types

# -------------------------
# Exceptions hierarchy
# -------------------------
class BsonError(Exception): pass

class BsonMarshalError(BsonError): pass
class BsonUnsupportedObjectError(BsonMarshalError): pass
class BsonUnsupportedKeyError(BsonMarshalError): pass
class BsonKeyWithZeroByteError(BsonUnsupportedKeyError): pass
class BsonInputTooBigError(BsonMarshalError): pass
class BsonBinaryTooBigError(BsonInputTooBigError): pass
class BsonIntegerTooBigError(BsonInputTooBigError): pass
class BsonStringTooBigError(BsonInputTooBigError): pass
class BsonDocumentTooBigError(BsonInputTooBigError): pass
class BsonCycleDetectedError(BsonMarshalError): pass

class BsonUnmarshalError(BsonError): pass
class BsonBrokenDataError(BsonUnmarshalError): pass
class BsonIncorrectSizeError(BsonBrokenDataError): pass
class BsonTooManyDataError(BsonBrokenDataError): pass
class BsonNotEnoughDataError(BsonBrokenDataError): pass
class BsonInvalidElementTypeError(BsonBrokenDataError): pass
class BsonInvalidStringError(BsonBrokenDataError): pass
class BsonStringSizeError(BsonBrokenDataError): pass
class BsonInconsistentStringSizeError(BsonBrokenDataError): pass
class BsonBadStringDataError(BsonBrokenDataError): pass
class BsonBadKeyDataError(BsonBrokenDataError): pass
class BsonRepeatedKeyDataError(BsonBrokenDataError): pass
class BsonBadArrayIndexError(BsonBrokenDataError): pass
class BsonInvalidBinarySubtypeError(BsonBrokenDataError): pass
class BsonInvalidArrayError(BsonUnmarshalError): pass

# Mapper-config related exceptions
class MapperConfigError(BsonError): pass
class MapperUnsupportedOptionError(MapperConfigError): pass

# -------------------------
# BSON type constants
# -------------------------
_BSON_DOUBLE = 0x01
_BSON_STRING = 0x02
_BSON_DOCUMENT = 0x03
_BSON_ARRAY = 0x04
_BSON_BINARY = 0x05
_BSON_UNDEFINED = 0x06
_BSON_OBJECTID = 0x07
_BSON_BOOLEAN = 0x08
_BSON_UTC_DATETIME = 0x09
_BSON_NULL = 0x0A
_BSON_REGEX = 0x0B
_BSON_DBPOINTER = 0x0C
_BSON_JSCODE = 0x0D
_BSON_SYMBOL = 0x0E
_BSON_JSCODE_SCOPE = 0x0F
_BSON_INT32 = 0x10
_BSON_TIMESTAMP = 0x11
_BSON_INT64 = 0x12
_BSON_DECIMAL128 = 0x13
_BSON_MINKEY = 0xFF
_BSON_MAXKEY = 0x7F

# Binary subtypes
_BINARY_SUBTYPE_GENERIC = 0
_BINARY_SUBTYPE_USER_DEFINED = 128  # metadata subtype

# Limits
_INT32_MIN = -2**31
_INT32_MAX = 2**31 - 1
_INT64_MIN = -2**63
_INT64_MAX = 2**63 - 1
_MAX_BSON_SIZE = _INT32_MAX

# -------------------------
# Utilities
# -------------------------
def _pack_int32(v: int) -> bytes:
    return struct.pack("<i", v)

def _unpack_int32(b: bytes) -> int:
    return struct.unpack("<i", b)[0]

def _pack_int64(v: int) -> bytes:
    return struct.pack("<q", v)

def _unpack_int64(b: bytes) -> int:
    return struct.unpack("<q", b)[0]

def _pack_double(v: float) -> bytes:
    return struct.pack("<d", v)

def _unpack_double(b: bytes) -> float:
    return struct.unpack("<d", b)[0]

def _to_cstring(s: str) -> bytes:
    b = s.encode("utf-8")
    if b'\\x00' in b:
        raise BsonKeyWithZeroByteError(f"Key contains NUL byte: {s!r}")
    return b + b'\\x00'

def _to_string_bytes(s: str) -> bytes:
    b = s.encode("utf-8")
    size = len(b) + 1
    if size > _INT32_MAX:
        raise BsonStringTooBigError("String too big")
    return _pack_int32(size) + b + b'\\x00'

def _now_millis_from_datetime(dt: datetime) -> int:
    if dt.tzinfo is None:
        raise BsonUnsupportedObjectError("datetime without tzinfo not supported")
    return int(dt.astimezone(timezone.utc).timestamp() * 1000)

def _datetime_from_millis(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)

def _is_namedtuple_instance(x):
    return isinstance(x, tuple) and hasattr(x, "_fields")

# Container types for cycle detection: only mutable containers
_CONTAINER_TYPES = (dict, list, bytearray)

# -------------------------
# Serializer
# -------------------------
class _BufferBuilder:
    def __init__(self):
        self.parts: List[bytes] = []
        self.size = 0
    def append(self, b: bytes):
        self.parts.append(b)
        self.size += len(b)
        if self.size > _MAX_BSON_SIZE:
            raise BsonDocumentTooBigError("Document size exceeded")
    def build(self) -> bytes:
        return b''.join(self.parts)

def _is_container(obj: Any) -> bool:
    try:
        has_props = any(isinstance(getattr(obj.__class__, a), property) for a in dir(obj.__class__))
    except Exception:
        has_props = False
    return isinstance(obj, _CONTAINER_TYPES) or is_dataclass(obj) or _is_namedtuple_instance(obj) or has_props

def _serialize_value(key: str, value: Any, visited: set, mapper: "Mapper") -> bytes:
    # Only track mutable containers for cycle detection to prevent false positives with tuples/namedtuples
    should_track = isinstance(value, _CONTAINER_TYPES)
    oid = id(value)
    if should_track and oid in visited:
        raise BsonCycleDetectedError("Cycle detected")
    if should_track:
        visited.add(oid)
    try:
        if _is_namedtuple_instance(value):
            d = {}
            for fname in value._fields:
                d[fname] = getattr(value, fname)
            typ = _BSON_DOCUMENT
            payload = _serialize_document(d, visited, mapper, field_order=list(value._fields))
        elif is_dataclass(value):
            d = {}
            order = []
            for f in dataclass_fields(value):
                order.append(f.name)
                d[f.name] = getattr(value, f.name)
            typ = _BSON_DOCUMENT
            payload = _serialize_document(d, visited, mapper, field_order=order)
        elif isinstance(value, float):
            typ = _BSON_DOUBLE
            payload = _pack_double(value)
        elif isinstance(value, bool):
            typ = _BSON_BOOLEAN
            payload = b'\\x01' if value else b'\\x00'
        elif value is None:
            typ = _BSON_NULL
            payload = b''
        elif isinstance(value, int):
            if _INT32_MIN <= value <= _INT32_MAX:
                typ = _BSON_INT32
                payload = struct.pack("<i", value)
            elif _INT64_MIN <= value <= _INT64_MAX:
                typ = _BSON_INT64
                payload = _pack_int64(value)
            else:
                raise BsonIntegerTooBigError("Integer out of 64-bit range")
        elif isinstance(value, (bytes, bytearray)):
            typ = _BSON_BINARY
            bdata = bytes(value)
            ln = len(bdata)
            if ln > _INT32_MAX:
                raise BsonBinaryTooBigError("Binary too big")
            payload = _pack_int32(ln) + bytes([_BINARY_SUBTYPE_GENERIC]) + bdata
        elif isinstance(value, str):
            typ = _BSON_STRING
            payload = _to_string_bytes(value)
        elif isinstance(value, dict):
            typ = _BSON_DOCUMENT
            payload = _serialize_document(value, visited, mapper)
        elif isinstance(value, (list, tuple)):
            typ = _BSON_ARRAY
            payload = _serialize_array(value, visited, mapper)
        elif isinstance(value, datetime):
            if value.tzinfo is None:
                raise BsonUnsupportedObjectError("datetime without tzinfo not allowed")
            typ = _BSON_UTC_DATETIME
            ms = _now_millis_from_datetime(value)
            payload = _pack_int64(ms)
        else:
            # properties
            props = []
            cls = value.__class__
            for name, attr in cls.__dict__.items():
                if isinstance(attr, property):
                    props.append(name)
            if props:
                doc = {}
                for name in sorted(props):
                    try:
                        v = getattr(value, name)
                    except Exception:
                        continue
                    doc[name] = v
                if not doc:
                    raise BsonUnsupportedObjectError("No readable properties to serialize")
                typ = _BSON_DOCUMENT
                payload = _serialize_document(doc, visited, mapper)
            else:
                raise BsonUnsupportedObjectError(f"Unsupported type for serialization: {type(value)}")
    finally:
        if should_track and oid in visited:
            visited.remove(oid)
    return bytes([typ]) + _to_cstring(key) + payload

def _serialize_array(arr, visited: set, mapper: "Mapper") -> bytes:
    doc = {}
    for i, v in enumerate(arr):
        doc[str(i)] = v
    return _serialize_document(doc, visited, mapper, array_mode=True)

def _collect_keep_types_for_document(doc: Dict[str,Any], keys_order: List[str], mapper: "Mapper") -> Optional[str]:
    if not mapper.keep_types:
        return None
    segments = []
    any_nonempty = False
    for k in keys_order:
        v = doc[k]
        seg = ''
        # tuple (but not namedtuple) -> 'tuple'
        if isinstance(v, tuple) and not _is_namedtuple_instance(v):
            seg = 'tuple'
        elif isinstance(v, bytes):
            seg = 'bytes'
        elif isinstance(v, bytearray):
            seg = 'bytearray'
        if seg:
            any_nonempty = True
        segments.append(seg)
    if not any_nonempty:
        return None
    return ':'.join(segments)

def _serialize_document(doc: Dict[str,Any], visited: set, mapper: "Mapper", field_order: Optional[List[str]]=None, array_mode: bool=False) -> bytes:
    if not isinstance(doc, dict):
        raise BsonUnsupportedObjectError("Document must be dict-like")
    # Immediate key checks
    for k in doc.keys():
        if not isinstance(k, str):
            raise BsonUnsupportedKeyError("Non-string key encountered")
        if '\\x00' in k:
            raise BsonKeyWithZeroByteError("Key contains zero byte")
    # Order keys
    if field_order is not None:
        keys = list(field_order)
    else:
        if array_mode:
            try:
                keys = sorted(doc.keys(), key=lambda x: int(x))
            except Exception:
                keys = list(doc.keys())
        else:
            keys = sorted(doc.keys())
    # cycle detection for this document container
    oid = id(doc)
    if oid in visited:
        raise BsonCycleDetectedError("Cycle detected")
    visited.add(oid)
    body_builder = _BufferBuilder()
    # compute metadata if needed
    metadata_value_bytes = None
    if mapper.keep_types:
        md = _collect_keep_types_for_document(doc, keys, mapper)
        if md is not None:
            metadata_value_bytes = md.encode("utf-8")
    # serialize each element
    for key in keys:
        val = doc[key]
        element = _serialize_value(key, val, visited, mapper)
        body_builder.append(element)
        if body_builder.size > _MAX_BSON_SIZE:
            visited.remove(oid)
            raise BsonDocumentTooBigError("Document exceeded max size while serializing")
    # append metadata if present and only if original doc does not already have such key
    if metadata_value_bytes is not None and "__metadata__" not in doc:
        key = "__metadata__"
        typ = _BSON_BINARY
        bdata = metadata_value_bytes
        ln = len(bdata)
        if ln > _INT32_MAX:
            visited.remove(oid)
            raise BsonBinaryTooBigError("metadata too big")
        payload = _pack_int32(ln) + bytes([_BINARY_SUBTYPE_USER_DEFINED]) + bdata
        element = bytes([typ]) + _to_cstring(key) + payload
        body_builder.append(element)
    body_builder.append(b'\\x00')
    body = body_builder.build()
    size = len(body) + 4
    if size > _MAX_BSON_SIZE:
        visited.remove(oid)
        raise BsonDocumentTooBigError("Document too big")
    doc_bytes = _pack_int32(size) + body
    visited.remove(oid)
    return doc_bytes

# -------------------------
# Deserializer / Reader
# -------------------------
class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.len = len(data)
    def read(self, n: int) -> bytes:
        if self.pos + n > self.len:
            raise BsonNotEnoughDataError("Not enough data")
        res = self.data[self.pos:self.pos+n]
        self.pos += n
        return res
    def peek(self, n:int) -> bytes:
        if self.pos + n > self.len:
            raise BsonNotEnoughDataError("Not enough data")
        return self.data[self.pos:self.pos+n]
    def read_byte(self) -> int:
        return self.read(1)[0]
    def remaining(self) -> int:
        return self.len - self.pos

def _read_cstring(r: _Reader) -> str:
    start = r.pos
    while True:
        if r.pos >= r.len:
            raise BsonBrokenDataError("CString not terminated")
        if r.data[r.pos] == 0:
            raw = r.data[start:r.pos]
            r.pos += 1
            try:
                s = raw.decode("utf-8")
            except UnicodeDecodeError:
                raise BsonBadKeyDataError("Key not valid UTF-8")
            return s
        r.pos += 1

def _ensure_within(enclosing_start: int, enclosing_size: int, pos_after_read: int):
    if pos_after_read - enclosing_start > enclosing_size:
        raise BsonBrokenDataError("Read past enclosing document size")

# Set of BSON types supported by our serializer
_VALID_SERIALIZER_TYPES = {
    _BSON_DOUBLE, _BSON_STRING, _BSON_DOCUMENT, _BSON_ARRAY, _BSON_BINARY,
    _BSON_BOOLEAN, _BSON_UTC_DATETIME, _BSON_NULL, _BSON_INT32, _BSON_INT64
}
# Types that exist in the BSON spec and must be validated/consumed but not stored
_SPEC_TYPES = {
    _BSON_DOUBLE, _BSON_STRING, _BSON_DOCUMENT, _BSON_ARRAY, _BSON_BINARY, _BSON_UNDEFINED,
    _BSON_OBJECTID, _BSON_BOOLEAN, _BSON_UTC_DATETIME, _BSON_NULL, _BSON_REGEX,
    _BSON_DBPOINTER, _BSON_JSCODE, _BSON_SYMBOL, _BSON_JSCODE_SCOPE, _BSON_INT32,
    _BSON_TIMESTAMP, _BSON_INT64, _BSON_DECIMAL128, _BSON_MINKEY, _BSON_MAXKEY
}

def _skip_bytes(r: _Reader, n: int):
    if n < 0:
        raise BsonBrokenDataError("Negative skip length")
    _ = r.read(n)

def _consume_string(r: _Reader, enclosing_start: int, enclosing_size: int) -> str:
    if r.remaining() < 4:
        raise BsonStringSizeError("String declared size missing")
    slen = _unpack_int32(r.read(4))
    if slen <= 0:
        raise BsonStringSizeError("Invalid string size")
    if slen - 1 > r.remaining():
        raise BsonInconsistentStringSizeError("String extends beyond enclosing document")
    raw = r.read(slen - 1)
    term = r.read(1)
    if term != b'\\x00':
        raise BsonBrokenDataError("String not NUL terminated")
    try:
        s = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise BsonBadStringDataError("Bad string UTF-8")
    _ensure_within(enclosing_start, enclosing_size, r.pos)
    return s

def _consume_document(r: _Reader, mapper: "Mapper", python_only_mode: bool, enclosing_start: int, enclosing_size: int) -> Dict[str,Any]:
    # parse embedded document and return dict
    start_pos = r.pos
    if r.remaining() < 4:
        raise BsonBrokenDataError("Not enough size")
    size = _unpack_int32(r.read(4))
    if size < 5:
        raise BsonIncorrectSizeError("Size smaller than minimal BSON document")
    if size > r.len - start_pos:
        raise BsonNotEnoughDataError("Document size greater than available data")
    doc_end = start_pos + size
    result = {}
    seen_keys = set()
    while True:
        if r.pos >= doc_end:
            raise BsonBrokenDataError("No terminating zero in embedded document")
        t = r.read_byte()
        if t == 0:
            break
        key = _read_cstring(r)
        if key in seen_keys:
            raise BsonRepeatedKeyDataError("Repeated key")
        seen_keys.add(key)
        # handle types
        if t == _BSON_DOUBLE:
            raw = r.read(8)
            _ensure_within(start_pos, size, r.pos)
            val = _unpack_double(raw)
            result[key] = val
        elif t == _BSON_STRING:
            s = _consume_string(r, start_pos, size)
            result[key] = s
        elif t == _BSON_DOCUMENT:
            val = _consume_document(r, mapper, python_only_mode, start_pos, size)
            result[key] = val
        elif t == _BSON_ARRAY:
            # read as document then convert to list, possibly with holes
            arr_doc = _consume_document(r, mapper, python_only_mode, start_pos, size)
            # check numeric indices, ignore metadata key
            indices = []
            for k in arr_doc.keys():
                if k == "__metadata__":
                    continue
                if not k.isdigit():
                    raise BsonBadArrayIndexError("Non-numeric array index")
                indices.append(int(k))
            if not indices:
                arr = []
            else:
                max_idx = max(indices)
                arr = [None] * (max_idx + 1)
                for k, v in arr_doc.items():
                    if k == "__metadata__":
                        continue
                    arr[int(k)] = v
            if python_only_mode and any(x is None for x in arr):
                raise BsonInvalidArrayError("Array holes not allowed in python_only mode")
            result[key] = arr
        elif t == _BSON_BINARY:
            if r.remaining() < 4:
                raise BsonBrokenDataError("Binary length missing")
            ln = _unpack_int32(r.read(4))
            if ln < 0:
                raise BsonBrokenDataError("Negative binary length")
            if r.remaining() < 1 + ln:
                raise BsonInconsistentStringSizeError("Binary extends beyond enclosing document")
            subtype = r.read_byte()
            data = r.read(ln)
            _ensure_within(start_pos, size, r.pos)
            # Strict validation of subtypes: only allow generic (0) and user-defined (128)
            if subtype not in (_BINARY_SUBTYPE_GENERIC, _BINARY_SUBTYPE_USER_DEFINED):
                raise BsonInvalidBinarySubtypeError("Invalid binary subtype")
            # accept metadata subtype 128 even if python_only False; but python_only rejects non-zero subtype generally
            if python_only_mode and subtype != _BINARY_SUBTYPE_GENERIC and not (key == "__metadata__" and subtype == _BINARY_SUBTYPE_USER_DEFINED):
                raise BsonInvalidBinarySubtypeError("Non-generic binary subtype in python_only mode")
            if key == "__metadata__" and subtype == _BINARY_SUBTYPE_USER_DEFINED:
                try:
                    md = data.decode("utf-8")
                except UnicodeDecodeError:
                    raise BsonBadStringDataError("Bad metadata UTF-8")
                result[key] = ("__metadata__user", md)
            else:
                result[key] = bytes(data)
        elif t == _BSON_BOOLEAN:
            b = r.read_byte()
            if b not in (0,1):
                if python_only_mode:
                    val = True
                else:
                    val = bool(b)
            else:
                val = bool(b)
            result[key] = val
            _ensure_within(start_pos, size, r.pos)
        elif t == _BSON_UTC_DATETIME:
            raw = r.read(8)
            ms = _unpack_int64(raw)
            dt = _datetime_from_millis(ms)
            result[key] = dt
            _ensure_within(start_pos, size, r.pos)
        elif t == _BSON_NULL:
            result[key] = None
            _ensure_within(start_pos, size, r.pos)
        elif t == _BSON_INT32:
            raw = r.read(4)
            v = _unpack_int32(raw)
            result[key] = v
            _ensure_within(start_pos, size, r.pos)
        elif t == _BSON_INT64:
            raw = r.read(8)
            v = _unpack_int64(raw)
            result[key] = v
            _ensure_within(start_pos, size, r.pos)
        elif t in _SPEC_TYPES:
            # Known BSON type but not produced by us: consume/validate structure but don't store
            _skip_spec_type(r, t, start_pos, size, key, python_only_mode)
        else:
            # completely unknown type
            raise BsonInvalidElementTypeError(f"Invalid element type: {t}")
    if r.pos != doc_end:
        if r.pos < doc_end:
            raise BsonNotEnoughDataError("Declared size larger than consumed")
        else:
            raise BsonTooManyDataError("Read beyond declared size")
    return result

def _skip_spec_type(r: _Reader, t: int, enclosing_start: int, enclosing_size: int, key: str, python_only_mode: bool):
    # If python_only mode and type couldn't have been produced by our serializer, throw
    if python_only_mode and t not in _VALID_SERIALIZER_TYPES:
        # allow metadata special case (handled earlier for binary)
        raise BsonInvalidElementTypeError(f"Type {t} not allowed in python_only")
    if t == _BSON_OBJECTID:
        # 12 bytes
        _skip_bytes(r, 12)
    elif t == _BSON_JSCODE:
        # string like: int32 size + bytes + 0
        _consume_string(r, enclosing_start, enclosing_size)
    elif t == _BSON_JSCODE_SCOPE:
        # int32 total size, then string code, then document
        # total is size of the whole JSCODE_SCOPE block (including this int32)
        if r.remaining() < 4:
            raise BsonBrokenDataError("JS code with scope size missing")
        total = _unpack_int32(r.read(4))
        if total < 5:
            raise BsonIncorrectSizeError("Invalid js code scope size")
        # validate that total fits inside the enclosing document
        if (r.pos - 4) + total > enclosing_start + enclosing_size:
            raise BsonInconsistentStringSizeError("JS code scope extends beyond enclosing document")
        # start_of_scope is position of the int32 we just read
        start_of_scope = r.pos - 4
        # code string: its length is contained and _consume_string will enforce bounds relative to start_of_scope and total
        _consume_string(r, start_of_scope, total)
        # embedded document
        _consume_document(r, None, python_only_mode, start_of_scope, total)
    elif t == _BSON_DECIMAL128:
        _skip_bytes(r, 16)
    elif t == _BSON_TIMESTAMP:
        _skip_bytes(r, 8)
    elif t == _BSON_REGEX:
        # two cstrings
        _read_cstring(r)
        _read_cstring(r)
    elif t == _BSON_DBPOINTER:
        # string + 12 bytes
        _consume_string(r, enclosing_start, enclosing_size)
        _skip_bytes(r, 12)
    elif t == _BSON_SYMBOL:
        _consume_string(r, enclosing_start, enclosing_size)
    elif t == _BSON_MINKEY or t == _BSON_MAXKEY or t == _BSON_UNDEFINED:
        # no bytes
        pass
    else:
        # Generic fallback: if unknown but in spec, we can't parse it -> error
        raise BsonInvalidElementTypeError(f"Unhandled spec type: {t}")
    _ensure_within(enclosing_start, enclosing_size, r.pos)

def _apply_keep_types_to_document(doc: Dict[str,Any], mapper: "Mapper"):
    md_key = "__metadata__"
    if md_key not in doc:
        return doc
    md_item = doc[md_key]
    if not (isinstance(md_item, tuple) and md_item[0] == "__metadata__user"):
        return doc
    mdstr = md_item[1]
    keys = [k for k in doc.keys() if k != md_key]
    # determine if array-like: all keys digits
    if keys and all(k.isdigit() for k in keys):
        keys_ordered = sorted(keys, key=lambda x: int(x))
    else:
        keys_ordered = sorted(keys)
    segments = mdstr.split(':') if mdstr != "" else []
    if len(segments) < len(keys_ordered):
        segments.extend([''] * (len(keys_ordered) - len(segments)))
    for idx, key in enumerate(keys_ordered):
        seg = segments[idx] if idx < len(segments) else ''
        val = doc[key]
        if seg == 'tuple':
            if isinstance(val, list):
                doc[key] = tuple(val)
        elif seg == 'bytes':
            if isinstance(val, (bytes, bytearray)):
                doc[key] = bytes(val)
        elif seg == 'bytearray':
            if isinstance(val, (bytes, bytearray)):
                doc[key] = bytearray(val)
    # convert metadata placeholder to raw bytes (user subtype)
    doc[md_key] = mdstr.encode("utf-8")
    return doc

# -------------------------
# Mapper class + module-level functions
# -------------------------
class Mapper:
    def __init__(self, **kwargs):
        allowed = {'python_only', 'keep_types'}
        for k in kwargs.keys():
            if k not in allowed:
                raise MapperUnsupportedOptionError(f"Unsupported option: {k}")
        self._python_only = bool(kwargs.get('python_only', False))
        self._keep_types = bool(kwargs.get('keep_types', False))
        # lock attribute modifications for config keys
        self._locked = True
    def __setattr__(self, name, value):
        if not hasattr(self, "_locked") or self.__dict__.get("_locked", False) is False:
            object.__setattr__(self, name, value)
            return
        if name in ("python_only", "keep_types"):
            raise AttributeError(f"Cannot set attribute {name}")
        object.__setattr__(self, name, value)
    def __delattr__(self, name):
        if name in ("python_only", "keep_types"):
            raise AttributeError(f"Cannot delete attribute {name}")
        object.__delattr__(self, name)
    @property
    def python_only(self) -> bool:
        return self._python_only
    @property
    def keep_types(self) -> bool:
        return self._keep_types
    def marshal(self, data: Any) -> bytes:
        # Accept dict or top-level namedtuple/dataclass/object-with-properties
        if isinstance(data, dict):
            top = data
        else:
            # allow namedtuple/dataclass/property-containing objects as root
            if _is_namedtuple_instance(data):
                top = {k: getattr(data, k) for k in data._fields}
            elif is_dataclass(data):
                top = {f.name: getattr(data, f.name) for f in dataclass_fields(data)}
            else:
                # check for properties
                props = []
                cls = data.__class__
                for name, attr in cls.__dict__.items():
                    if isinstance(attr, property):
                        props.append(name)
                if props:
                    top = {}
                    for name in sorted(props):
                        try:
                            top[name] = getattr(data, name)
                        except Exception:
                            continue
                    if not top:
                        raise BsonUnsupportedObjectError("Top-level object has no readable properties")
                else:
                    raise BsonUnsupportedObjectError("Top-level object must be dict or supported object")
        visited = set()
        return _serialize_document(top, visited, self)
    def unmarshal(self, data: bytes) -> Dict[str,Any]:
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise BsonBrokenDataError("Data must be bytes-like")
        b = bytes(data)
        reader = _Reader(b)
        # parse top-level document
        if reader.remaining() < 4:
            raise BsonBrokenDataError("Not enough data for size")
        start = reader.pos
        size = _unpack_int32(reader.read(4))
        if size < 5:
            raise BsonIncorrectSizeError("Top-level size too small")
        if size != len(b):
            if size < len(b):
                raise BsonTooManyDataError("More data provided than declared")
            else:
                raise BsonNotEnoughDataError("Less data provided than declared")
        # reset and parse via helper to get full validations and structure
        reader.pos = 0
        doc = _consume_document(reader, self, self.python_only, enclosing_start=0, enclosing_size=size)
        # apply keep_types if requested
        try:
            _apply_keep_types_to_document(doc, self)
        except Exception as e:
            raise BsonBadStringDataError("Bad metadata") from e
        return doc

_default_mapper = Mapper()

def marshal(data: Dict[str,Any]) -> bytes:
    return _default_mapper.marshal(data)

def unmarshal(data: bytes) -> Dict[str,Any]:
    return _default_mapper.unmarshal(data)

# For convenience exports
__all__ = [
    'marshal', 'unmarshal', 'Mapper', 'BsonError',
    'BsonMarshalError', 'BsonUnmarshalError', 'MapperConfigError',
    'MapperUnsupportedOptionError', 'BsonCycleDetectedError',
]