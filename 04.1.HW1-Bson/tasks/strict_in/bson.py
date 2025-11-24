from __future__ import annotations
import struct
from datetime import datetime, timezone
from typing import Any, Dict, Set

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

_TYPE_DOUBLE = 0x01
_TYPE_STRING = 0x02
_TYPE_DOCUMENT = 0x03
_TYPE_ARRAY = 0x04
_TYPE_BINARY = 0x05
_TYPE_UNDEFINED = 0x06
_TYPE_OBJECTID = 0x07
_TYPE_BOOLEAN = 0x08
_TYPE_UTC_DATETIME = 0x09
_TYPE_NULL = 0x0A
_TYPE_REGEX = 0x0B
_TYPE_DBPOINTER = 0x0C
_TYPE_CODE = 0x0D
_TYPE_SYMBOL = 0x0E
_TYPE_CODE_WITH_SCOPE = 0x0F
_TYPE_INT32 = 0x10
_TYPE_TIMESTAMP = 0x11
_TYPE_INT64 = 0x12
_TYPE_DECIMAL128 = 0x13

DOC_MIN_SIZE = 5
INT32_MIN = -2**31
INT32_MAX = 2**31 - 1
INT64_MIN = -2**63
INT64_MAX = 2**63 - 1

def _is_valid_element_code(code: int) -> bool:
    return (1 <= code <= 19) or code in (127, 255)

def _pack_cstring(s: str) -> bytes:
    try:
        b = s.encode('utf-8')
    except Exception as e:
        raise BsonUnsupportedKeyError from e
    if b.find(b'\x00') != -1:
        raise BsonKeyWithZeroByteError("Key contains zero byte")
    return b + b'\x00'

def _pack_string_value(s: str) -> bytes:
    b = s.encode('utf-8')
    length = len(b) + 1
    if length <= 0 or length > INT32_MAX:
        raise BsonStringTooBigError("String too large")
    return struct.pack('<i', length) + b + b'\x00'

def marshal(data: Any) -> bytes:
    if not isinstance(data, dict):
        raise BsonUnsupportedObjectError("Top-level must be dict")
    visited: Set[int] = set()
    visited.add(id(data))
    try:
        return _marshal_doc(data, visited)
    finally:
        visited.discard(id(data))

def _marshal_doc(doc: Dict[str, Any], visited: Set[int]) -> bytes:
    for k in doc.keys():
        if not isinstance(k, str):
            raise BsonUnsupportedKeyError("Non-string key")
        if k.encode('utf-8').find(b'\x00') != -1:
            raise BsonKeyWithZeroByteError("Key contains zero")
    parts = bytearray()
    for key in sorted(doc.keys()):
        parts.extend(_marshal_elem(key, doc[key], visited))
        if 4 + len(parts) + 1 > INT32_MAX:
            raise BsonDocumentTooBigError("Doc too big")
    return struct.pack('<i', 4 + len(parts) + 1) + bytes(parts) + b'\x00'

def _marshal_elem(key: str, value: Any, visited: Set[int]) -> bytes:
    key_cs = _pack_cstring(key)
    if isinstance(value, float):
        return bytes([_TYPE_DOUBLE]) + key_cs + struct.pack('<d', value)
    if isinstance(value, str):
        return bytes([_TYPE_STRING]) + key_cs + _pack_string_value(value)
    if isinstance(value, dict):
        vid = id(value)
        if vid in visited:
            raise BsonCycleDetectedError("Cycle")
        visited.add(vid)
        try:
            b = _marshal_doc(value, visited)
        finally:
            visited.remove(vid)
        return bytes([_TYPE_DOCUMENT]) + key_cs + b
    if isinstance(value, (list, tuple)):
        vid = id(value)
        if vid in visited:
            raise BsonCycleDetectedError("Cycle")
        visited.add(vid)
        try:
            parts = bytearray()
            for i,v in enumerate(value):
                parts.extend(_marshal_elem(str(i), v, visited))
            total = 4 + len(parts) + 1
            if total > INT32_MAX:
                raise BsonDocumentTooBigError("Array too big")
            return bytes([_TYPE_ARRAY]) + key_cs + struct.pack('<i', total) + bytes(parts) + b'\x00'
        finally:
            visited.remove(vid)
    if isinstance(value, (bytes, bytearray)):
        bval = bytes(value)
        l = len(bval)
        if l > INT32_MAX:
            raise BsonBinaryTooBigError("Binary too big")
        return bytes([_TYPE_BINARY]) + key_cs + struct.pack('<i', l) + bytes([0]) + bval
    if isinstance(value, bool):
        return bytes([_TYPE_BOOLEAN]) + key_cs + (b'\x01' if value else b'\x00')
    if value is None:
        return bytes([_TYPE_NULL]) + key_cs
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise BsonUnsupportedObjectError("datetime tz required")
        ms = int(value.astimezone(timezone.utc).timestamp()*1000)
        if not (INT64_MIN <= ms <= INT64_MAX):
            raise BsonIntegerTooBigError("datetime out")
        return bytes([_TYPE_UTC_DATETIME]) + key_cs + struct.pack('<q', ms)
    if isinstance(value, int):
        if INT32_MIN <= value <= INT32_MAX:
            return bytes([_TYPE_INT32]) + key_cs + struct.pack('<i', value)
        if INT64_MIN <= value <= INT64_MAX:
            return bytes([_TYPE_INT64]) + key_cs + struct.pack('<q', value)
        raise BsonIntegerTooBigError("int too big")
    raise BsonUnsupportedObjectError(f"Unsupported {type(value)}")

class _Reader:
    def __init__(self,b:bytes):
        self._b = b
        self._len = len(b)
        self._pos = 0
    def tell(self):
        return self._pos
    def read(self,n:int)->bytes:
        if self._pos + n > self._len:
            raise BsonBrokenDataError("Unexpected end")
        r = self._b[self._pos:self._pos+n]
        self._pos += n
        return r
    def read_byte(self)->int:
        return self.read(1)[0]
    def peek(self,n:int)->bytes:
        if self._pos + n > self._len:
            raise BsonBrokenDataError("Unexpected end")
        return self._b[self._pos:self._pos+n]
    def read_cstring_raw(self, end:int) -> bytes:
        start = self._pos
        idx = self._b.find(b'\x00', start, end)
        if idx == -1:
            raise BsonBadStringDataError("Missing cstring terminator")
        raw = self._b[start:idx]
        self._pos = idx+1
        return raw

def unmarshal(data: bytes) -> Dict[str, Any]:
    if not isinstance(data,(bytes,bytearray)):
        raise TypeError("bytes-like expected")
    b = bytes(data)
    n = len(b)
    if n < 4:
        raise BsonBrokenDataError("Not enough data")
    (size,) = struct.unpack('<i', b[0:4])
    if size < DOC_MIN_SIZE:
        raise BsonIncorrectSizeError("size too small")
    if size > n:
        raise BsonNotEnoughDataError("size > provided")
    r = _Reader(b)
    r.read(4)
    doc = _unmarshal_doc(r, 0, size)
    if r.tell() < n:
        raise BsonTooManyDataError("Extra data after document")
    return doc

def _unmarshal_doc(r:_Reader, start:int, size:int) -> Dict[str, Any]:
    end = start + size
    res:Dict[str,Any]={}
    seen=set()
    while True:
        if r.tell() >= end:
            raise BsonBrokenDataError("Document truncated")
        typ = r.read_byte()
        if typ == 0:
            if r.tell() != end:
                raise BsonBrokenDataError("Terminator mismatch")
            break
        if not _is_valid_element_code(typ):
            raise BsonInvalidElementTypeError("Invalid type")
        
        try:
            raw_key = r.read_cstring_raw(end)
            key = raw_key.decode('utf-8')
        except UnicodeDecodeError:
            raise BsonBadKeyDataError("Bad utf8 in key")
        
        if key in seen:
            raise BsonRepeatedKeyDataError("Repeated key")
        seen.add(key)
        
        if typ == _TYPE_UNDEFINED:
            continue
        if typ == _TYPE_OBJECTID:
            if r.tell()+12 > end:
                raise BsonBrokenDataError("ObjectId truncated")
            r.read(12)
            continue
        
        if typ == _TYPE_DOUBLE:
            if r.tell()+8 > end:
                raise BsonBrokenDataError("Double truncated")
            val = struct.unpack('<d', r.read(8))[0]
        elif typ == _TYPE_STRING:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("String length truncated")
            (length,) = struct.unpack('<i', r.read(4))
            if length <= 0:
                raise BsonStringSizeError("Bad string length")
            if r.tell() + length >= end:
                raise BsonInconsistentStringSizeError("String beyond doc")
            term_pos = r.tell() + length - 1
            if r._b[term_pos] != 0:
                raise BsonInconsistentStringSizeError("No null terminator at declared end")
            raw = r.read(length)
            try:
                val = raw[:-1].decode('utf-8')
            except UnicodeDecodeError:
                raise BsonBadStringDataError("Bad utf8 in string")
        elif typ == _TYPE_DOCUMENT:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("Embedded size truncated")
            (nsz,) = struct.unpack('<i', r.read(4))
            if nsz < DOC_MIN_SIZE:
                raise BsonIncorrectSizeError("Nested size too small")
            nested_start = r.tell()-4
            nested_end = nested_start + nsz
            if nested_end > end:
                raise BsonBrokenDataError("Nested beyond parent")
            val = _unmarshal_doc(r, nested_start, nsz)
        elif typ == _TYPE_ARRAY:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("Array size truncated")
            (nsz,) = struct.unpack('<i', r.read(4))
            if nsz < DOC_MIN_SIZE:
                raise BsonIncorrectSizeError("Array size too small")
            nested_start = r.tell()-4
            nested_end = nested_start + nsz
            if nested_end > end:
                raise BsonBrokenDataError("Array beyond parent")
            arrdoc = _unmarshal_doc(r, nested_start, nsz)
            indices=[]
            for k in arrdoc.keys():
                if not k.isdigit():
                    raise BsonBadArrayIndexError("Non-numeric index")
                if len(k)>1 and k[0]=='0':
                    raise BsonBadArrayIndexError("Leading zero")
                indices.append(int(k))
            maxidx = max(indices) if indices else -1
            arr=[None]*(maxidx+1)
            for k,v in arrdoc.items():
                idx=int(k)
                if arr[idx] is not None:
                    raise BsonRepeatedKeyDataError("Repeated index")
                arr[idx]=v
            val = arr
        elif typ == _TYPE_BINARY:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("Binary length truncated")
            (length,) = struct.unpack('<i', r.read(4))
            if length < 0:
                raise BsonBinaryTooBigError("Negative length")
            if r.tell()+1 > end:
                raise BsonBrokenDataError("Binary subtype truncated")
            subtype = r.read_byte()
            if r.tell()+length > end:
                raise BsonBrokenDataError("Binary payload truncated")
            raw = r.read(length)
            if 10 <= subtype <= 127:
                raise BsonInvalidBinarySubtypeError("Invalid binary subtype")
            if subtype == 0:
                val = bytes(raw)
            elif 1 <= subtype <= 9 or 128 <= subtype <= 255:
                continue
            else:
                continue
        elif typ == _TYPE_BOOLEAN:
            if r.tell()+1 > end:
                raise BsonBrokenDataError("Boolean truncated")
            b = r.read_byte()
            if b not in (0,1):
                raise BsonBrokenDataError("Bad boolean")
            val = bool(b)
        elif typ == _TYPE_UTC_DATETIME:
            if r.tell()+8 > end:
                raise BsonBrokenDataError("Datetime truncated")
            (ms,) = struct.unpack('<q', r.read(8))
            val = datetime.fromtimestamp(ms/1000.0, tz=timezone.utc)
        elif typ == _TYPE_NULL:
            val = None
        elif typ == _TYPE_REGEX:
            try:
                pat_raw = r.read_cstring_raw(end)
                pat_raw.decode('utf-8')
            except UnicodeDecodeError:
                raise BsonBadStringDataError("Bad utf8 in regex pattern")
            try:
                opt_raw = r.read_cstring_raw(end)
                opt_raw.decode('utf-8')
            except UnicodeDecodeError:
                raise BsonBadStringDataError("Bad utf8 in regex options")
            continue
        elif typ == _TYPE_DBPOINTER:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("DBPointer length truncated")
            (length,) = struct.unpack('<i', r.read(4))
            if length <= 0:
                raise BsonStringSizeError("DBPointer bad length")
            if r.tell()+length+12 > end:
                raise BsonBrokenDataError("DBPointer beyond doc")
            raw = r.read(length)
            if raw[-1] != 0:
                raise BsonBrokenDataError("DBPointer missing null")
            r.read(12)
            continue
        elif typ == _TYPE_CODE:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("Code length truncated")
            (length,) = struct.unpack('<i', r.read(4))
            if length <= 0:
                raise BsonStringSizeError("Code bad length")
            if r.tell()+length > end:
                raise BsonBrokenDataError("Code beyond doc")
            raw = r.read(length)
            if raw[-1] != 0:
                raise BsonBrokenDataError("Code missing null")
            try:
                raw[:-1].decode('utf-8')
            except UnicodeDecodeError:
                raise BsonBadStringDataError("Bad utf8 in code")
            continue
        elif typ == _TYPE_SYMBOL:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("Symbol length truncated")
            (length,) = struct.unpack('<i', r.read(4))
            if length <= 0:
                raise BsonStringSizeError("Symbol bad length")
            if r.tell()+length > end:
                raise BsonBrokenDataError("Symbol beyond doc")
            raw = r.read(length)
            if raw[-1] != 0:
                raise BsonBrokenDataError("Symbol missing null")
            try:
                raw[:-1].decode('utf-8')
            except UnicodeDecodeError:
                raise BsonBadStringDataError("Bad utf8 in symbol")
            continue
        elif typ == _TYPE_CODE_WITH_SCOPE:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("CodeWS size truncated")
            (total_size,) = struct.unpack('<i', r.read(4))
            nested_start = r.tell()-4
            nested_end = nested_start + total_size
            if total_size >= DOC_MIN_SIZE and nested_end <= end:
                to_skip = total_size - 4
                if to_skip > 0:
                    if r.tell() + to_skip > end:
                        raise BsonBrokenDataError("CodeWS beyond parent")
                    r.read(to_skip)
                continue
            else:
                str_len = total_size
                if str_len <= 0:
                    raise BsonStringSizeError("Bad code string length")
                if r.tell() + str_len >= end:
                    raise BsonInconsistentStringSizeError("Code string beyond doc")
                term_pos = r.tell() + str_len - 1
                if r._b[term_pos] != 0:
                    raise BsonInconsistentStringSizeError("No null terminator at declared code end")
                r.read(str_len)
                if r.tell() + 4 > end:
                    raise BsonBrokenDataError("Scope size truncated")
                (scopesz,) = struct.unpack('<i', r.read(4))
                if scopesz < DOC_MIN_SIZE:
                    raise BsonIncorrectSizeError("Scope size too small")
                scope_start = r.tell()-4
                scope_end = scope_start + scopesz
                if scope_end > end:
                    raise BsonBrokenDataError("Scope beyond parent")
                to_skip_scope = scopesz - 4
                if to_skip_scope > 0:
                    r.read(to_skip_scope)
                continue
        elif typ == _TYPE_INT32:
            if r.tell()+4 > end:
                raise BsonBrokenDataError("int32 truncated")
            (ival,) = struct.unpack('<i', r.read(4))
            val = int(ival)
        elif typ == _TYPE_TIMESTAMP:
            if r.tell()+8 > end:
                raise BsonBrokenDataError("timestamp truncated")
            r.read(8)
            continue
        elif typ == _TYPE_INT64:
            if r.tell()+8 > end:
                raise BsonBrokenDataError("int64 truncated")
            (ival,) = struct.unpack('<q', r.read(8))
            val = int(ival)
        elif typ == _TYPE_DECIMAL128:
            if r.tell()+16 > end:
                raise BsonBrokenDataError("decimal truncated")
            r.read(16)
            continue
        elif typ in (127,255):
            continue
        else:
            raise BsonInvalidElementTypeError("Unhandled type")
        res[key] = val
    return res
