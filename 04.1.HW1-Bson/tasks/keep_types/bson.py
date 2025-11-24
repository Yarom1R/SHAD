from __future__ import annotations

import struct
import datetime
from typing import Any, Iterable, List, Tuple


INT32_MIN = -(2 ** 31)
INT32_MAX = 2 ** 31 - 1
INT64_MIN = -(2 ** 63)
INT64_MAX = 2 ** 63 - 1

_META_KEY = "__metadata__"
_META_SUBTYPE = 128


class MapperConfigError(ValueError):
    pass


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


class BsonInvalidBinarySubtypeError(BsonBrokenDataError):
    pass


class BsonBadArrayIndexError(BsonBrokenDataError):
    pass


class BsonInvalidArrayError(BsonBrokenDataError):
    pass


def marshal(data: Any) -> bytes:
    return Mapper().marshal(data)


def unmarshal(data: Any) -> Any:
    return Mapper().unmarshal(data)


class Mapper:
    def __init__(self, **kwargs: Any) -> None:
        for k in kwargs.keys():
            if k not in ("python_only", "keep_types"):
                raise MapperConfigError("unsupported option")
        self._python_only: bool = bool(kwargs.get("python_only", False))
        self._keep_types: bool = bool(kwargs.get("keep_types", False))

    @property
    def python_only(self) -> bool:
        return self._python_only

    @property
    def keep_types(self) -> bool:
        return self._keep_types

    def marshal(self, data: Any) -> bytes:
        encoder = _Encoder(self._keep_types)
        if not isinstance(data, dict):
            raise BsonUnsupportedObjectError("marshal expects dict")
        return encoder.parse_doc(data.items(), sort_keys=True, meta_prefix=None)

    def unmarshal(self, data: Any) -> Any:
        b = bytes(data)
        if len(b) < 4:
            raise BsonBrokenDataError("not enough for size")
        size = struct.unpack_from("<i", b, 0)[0]
        if size < 5:
            raise BsonIncorrectSizeError("size too small")
        if size < len(b):
            raise BsonTooManyDataError("too many data")
        if size > len(b):
            raise BsonNotEnoughDataError("not enough data")
        val, end = _decode_document(b, 0, 0 + size, self._python_only, self._keep_types, is_array_doc=False)
        if end != size:
            raise BsonBrokenDataError("bad document end")
        return val

class _Encoder:
    def __init__(self, keep_types: bool) -> None:
        self._seen: List[int] = []
        self._keep_types = keep_types
    def parse_doc(self, items: Iterable[Tuple[str, Any]],
                        sort_keys: bool, meta_prefix: List[str] | None) -> bytes:
        items_list = list(items)
        for k, _ in items_list:
            if not isinstance(k, str):
                raise BsonUnsupportedKeyError("key must be str")
        for k, _ in items_list:
            if "\x00" in k:
                raise BsonKeyWithZeroByteError("key contains NUL byte")
        for _, v in items_list:
            if not self._is_supported_immediate_type(v):
                raise BsonUnsupportedObjectError(f"unsupported type: {type(v)!r}")
        if sort_keys:
            items_list = sorted(items_list, key=lambda kv: kv[0])
        buffer = bytearray()
        meta_tokens: List[str] = []
        for key, val in items_list:
            if self._keep_types:
                if isinstance(val, tuple):
                    meta_tokens.append("tuple")
                elif isinstance(val, bytearray):
                    meta_tokens.append("bytearray")
                else:
                    meta_tokens.append("")
            t, enco = self._encode_value(val)
            buffer.append(t)
            buffer.extend(self._encode_cstring(key))
            buffer.extend(enco)
        if self._keep_types:
            if any(token for token in meta_tokens):
                meta_data = ":".join(meta_tokens).encode("utf-8")
                if len(meta_data) > INT32_MAX:
                    raise BsonDocumentTooBigError("metadata too big")
                buffer.append(0x05)
                buffer.extend(self._encode_cstring(_META_KEY))
                buffer.extend(struct.pack("<i", len(meta_data)))
                buffer.append(_META_SUBTYPE)
                buffer.extend(meta_data)
        size = 4 + len(buffer) + 1
        return struct.pack("<i", size) + buffer + b"\x00"
    def _encode_cstring(self, s: str) -> bytes:
        b = s.encode("utf-8")
        return b + b"\x00"

    def _is_supported_immediate_type(self, v: Any) -> bool:
        if isinstance(v, (bool, int, float, str, dict, list, tuple, bytes, bytearray, datetime.datetime)):
            return True
        if v is None:
            return True
        return False

    def _encode_string(self, s: str) -> bytes:
        b = s.encode("utf-8")
        length = len(b) + 1
        if length - 1 > INT32_MAX:
            raise BsonStringTooBigError("string too big")
        return struct.pack("<i", length) + b + b"\x00"

    def _encode_array(self, seq: Iterable[Any]) -> bytes:
        items = [(str(i), v) for i, v in enumerate(seq)]
        meta_prefix: List[str] | None = None
        if self._keep_types and isinstance(seq, tuple):
            meta_prefix = ["tuple"]
        elif self._keep_types and isinstance(seq, list):
            meta_prefix = []
        return self.parse_doc(items, sort_keys=False, meta_prefix=meta_prefix)

    def _encode_value(self, val: Any) -> Tuple[int, bytes]:
        if isinstance(val, bool):
            return 0x08, (b"\x01" if val else b"\x00")
        if isinstance(val, int):
            if val < INT64_MIN or val > INT64_MAX:
                raise BsonIntegerTooBigError("integer out of 64-bit range")
            if INT32_MIN <= val <= INT32_MAX:
                return 0x10, struct.pack("<i", val)
            return 0x12, struct.pack("<q", val)
        if isinstance(val, float):
            return 0x01, struct.pack("<d", val)
        if isinstance(val, str):
            return 0x02, self._encode_string(val)
        if isinstance(val, dict):
            objid = id(val)
            if objid in self._seen:
                raise BsonCycleDetectedError("cycle detected")
            self._seen.append(objid)
            try:
                enco = self.parse_doc(val.items(), sort_keys=True, meta_prefix=None)
            finally:
                self._seen.pop()
            return 0x03, enco
        if isinstance(val, (list, tuple)):
            objid = id(val)
            if objid in self._seen:
                raise BsonCycleDetectedError("cycle detected")
            self._seen.append(objid)
            try:
                enco = self._encode_array(val)
            finally:
                self._seen.pop()
            return 0x04, enco
        if isinstance(val, (bytes, bytearray)):
            b = bytes(val)
            length = len(b)
            if length > INT32_MAX:
                raise BsonBinaryTooBigError("binary too big")
            return 0x05, struct.pack("<i", length) + b"\x00" + b
        if isinstance(val, datetime.datetime):
            if val.tzinfo is None:
                raise BsonUnsupportedObjectError("datetime must be timezone-aware")
            ts = val.astimezone(datetime.timezone.utc).timestamp()
            ms = int(ts * 1000)
            return 0x09, struct.pack("<q", ms)
        if val is None:
            return 0x0A, b""
        raise BsonUnsupportedObjectError(f"unsupported type: {type(val)!r}")


def _ensure_available(pos: int, need: int, end: int) -> None:
    if pos + need > end:
        raise BsonBrokenDataError("out of document bounds")


def _read_int32(b: bytes, pos: int, end: int) -> Tuple[int, int]:
    _ensure_available(pos, 4, end)
    return struct.unpack_from("<i", b, pos)[0], pos + 4


def _read_double(b: bytes, pos: int, end: int) -> Tuple[float, int]:
    _ensure_available(pos, 8, end)
    return struct.unpack_from("<d", b, pos)[0], pos + 8

def _read_int64(b: bytes, pos: int, end: int) -> Tuple[int, int]:
    _ensure_available(pos, 8, end)
    return struct.unpack_from("<q", b, pos)[0], pos + 8


def _read_cstring_key(b: bytes, pos: int, end: int) -> Tuple[str, int]:
    nul = b.find(b"\x00", pos, end)
    if nul == -1:
        raise BsonBrokenDataError("unterminated key cstring")
    try:
        s = b[pos:nul].decode("utf-8")
    except UnicodeDecodeError:
        raise BsonBadKeyDataError("bad key data")
    return s, nul + 1


def _read_cstring(b: bytes, pos: int, end: int) -> Tuple[str, int]:
    nul = b.find(b"\x00", pos, end)
    if nul == -1:
        raise BsonInvalidStringError("unterminated cstring")
    try:
        s = b[pos:nul].decode("utf-8")
    except UnicodeDecodeError:
        raise BsonBadStringDataError("bad cstring data")
    return s, nul + 1


def _read_string(b: bytes, pos: int, end: int, doc_end: int) -> Tuple[str, int]:
    length, pos = _read_int32(b, pos, end)
    if length <= 0:
        raise BsonStringSizeError("non-positive string size")
    if pos + length >= doc_end:
        raise BsonInconsistentStringSizeError("string out of doc")
    _ensure_available(pos, length, end)
    data = b[pos : pos + length - 1]
    terminator = b[pos + length - 1]
    if terminator != 0:
        raise BsonBrokenDataError("no zero after string")
    try:
        s = data.decode("utf-8")
    except UnicodeDecodeError:
        raise BsonBadStringDataError("bad string data")
    pos = pos + length
    return s, pos


def _decode_document(
    b: bytes,
    pos: int,
    end: int,
    python_only: bool,
    keep_types: bool,
    is_array_doc: bool,
) -> Tuple[dict, int]:
    length, pos_after_len = _read_int32(b, pos, end)
    if length < 5:
        raise BsonIncorrectSizeError("doc size too small")
    doc_end = pos + length
    if doc_end > end:
        raise BsonBrokenDataError("document exceeds container")
    pos = pos_after_len
    result: dict = {}
    seen_keys: set[str] = set()
    keys_order: List[str] = []
    metadata_text: str | None = None
    while True:
        if pos >= doc_end:
            raise BsonBrokenDataError("no terminator for document")
        #type: ignore
        t = b[pos]
        pos = int(pos) + 1
        if t == 0:
            break
        key, pos = _read_cstring_key(b, pos, doc_end)
        if key == _META_KEY and t == 0x05:
            saved_pos = pos
            length, p2 = _read_int32(b, saved_pos, doc_end)
            _ensure_available(p2, 1, doc_end)
            subtype = b[p2]
            if subtype == _META_SUBTYPE:
                val, pos = _decode_binary_maybe_metadata(b, saved_pos, doc_end, python_only)
                if isinstance(val, str):
                    metadata_text = val
                continue
        if key in seen_keys:
            raise BsonRepeatedKeyDataError("repeated key")
        val, pos = _decode_value_by_type(t, b, pos, doc_end, python_only, keep_types, current_key=key)
        if val is not _SKIP:
            result[key] = val
            keys_order.append(key)
        seen_keys.add(key)
    if pos != doc_end:
        raise BsonBrokenDataError("bad document size alignment")
    if keep_types and metadata_text is not None:
        tokens = metadata_text.split(":") if metadata_text != "" else []
        if is_array_doc:
            if tokens:
                elem_tokens = tokens[1:] if tokens and tokens[0] in ("tuple", "list") else tokens
                for i, token in enumerate(elem_tokens):
                    k = str(i)
                    if k in result:
                        v = result[k]
                        if token == "tuple" and isinstance(v, list):
                            result[k] = tuple(v)
                        elif token == "bytearray" and isinstance(v, (bytes, bytearray)):
                            result[k] = bytearray(v)
        else:
            for idx, token in enumerate(tokens):
                if idx >= len(keys_order):
                    break
                k = keys_order[idx]
                if k in result:
                    v = result[k]
                    if token == "tuple" and isinstance(v, list):
                        result[k] = tuple(v)
                    elif token == "bytearray" and isinstance(v, (bytes, bytearray)):
                        result[k] = bytearray(v)
    return result, doc_end


def _decode_array(b: bytes, pos: int, end: int, python_only: bool, keep_types: bool) -> Tuple[Any, int]:
    length, pos_after_len = _read_int32(b, pos, end)
    if length < 5:
        raise BsonIncorrectSizeError("array size too small")
    doc_end = pos + length
    if doc_end > end:
        raise BsonBrokenDataError("array exceeds container")
    pos = pos_after_len
    #type: ignore
    arr: List[Any] = []
    seen_indexes: set[int] = set()
    metadata_text: str | None = None
    while True:
        if pos >= doc_end:
            raise BsonBrokenDataError("no terminator for array")
        #type: ignore
        t = b[pos]
        pos = int(pos) + 1
        if t == 0:
            break
        idx_str, pos = _read_cstring(b, pos, doc_end)
        if idx_str == _META_KEY and t == 0x05:
            val, pos = _decode_binary_maybe_metadata(b, pos, doc_end, python_only)
            if isinstance(val, str):
                metadata_text = val
            continue
        if not idx_str or not idx_str.isdigit():
            raise BsonBadArrayIndexError("bad array index")
        if len(idx_str) > 1 and idx_str[0] == '0':
            raise BsonBadArrayIndexError("leading zero index")
        idx = int(idx_str)
        if idx < 0:
            raise BsonBadArrayIndexError("negative index")
        if idx in seen_indexes:
            raise BsonRepeatedKeyDataError("repeated index")
        #type: ignore
        if python_only and idx != len(arr):
            raise BsonInvalidArrayError("holes are not allowed in strict mode")
        val, pos = _decode_value_by_type(t, b, pos, doc_end, python_only, keep_types, current_key=idx_str)
        #type: ignore
        while len(arr) < idx:
            if python_only:
                raise BsonInvalidArrayError("holes are not allowed in strict mode")
            #type: ignore
            arr.append(None)
        if val is _SKIP:
            #type: ignore
            if len(arr) == idx:
                #type: ignore
                arr.append(None)
            else:
                #type: ignore
                arr[idx] = None
        else:
            if len(arr) == idx:
                #type: ignore
                arr.append(val)
            else:
                #type: ignore
                arr[idx] = val
        seen_indexes.add(idx)
    if pos != doc_end:
        raise BsonBrokenDataError("bad array size alignment")
    if keep_types and metadata_text:
        tokens = metadata_text.split(":")
        #type: ignore
        if tokens and len(tokens) == len(arr) + 1 and tokens[0] in ("tuple", "list"):
            container_token = tokens[0]
            elem_tokens = tokens[1:]
            tupl = container_token == "tuple"
        else:
            elem_tokens = tokens
            tupl = False
        for i, token in enumerate(elem_tokens):
            #type: ignore
            if i < len(arr):
                #type: ignore
                v = arr[i]
                if token == "tuple" and isinstance(v, list):
                    #type: ignore
                    arr[i] = tuple(v)
                elif token == "bytearray" and isinstance(v, (bytes, bytearray)):
                    #type: ignore
                    arr[i] = bytearray(v)
        if tupl:
            #type: ignore
            return tuple(arr), doc_end
    #type: ignore
    return arr, doc_end


_SKIP = object()


def _decode_binary_maybe_metadata(b: bytes, pos: int, end: int, python_only: bool) -> Tuple[Any, int]:
    length, pos = _read_int32(b, pos, end)
    _ensure_available(pos, 1, end)
    subtype = b[pos]
    pos += 1
    _ensure_available(pos, length, end)
    data = b[pos : pos + length]
    pos += length
    if subtype == _META_SUBTYPE:
        try:
            s = data.decode("utf-8")
        except UnicodeDecodeError:
            raise BsonBadStringDataError("bad metadata data")
        return s, pos
    if python_only:
        raise BsonInvalidBinarySubtypeError("invalid binary subtype in strict mode")
    return _SKIP, pos


def _decode_value_by_type(
    t: int,
    b: bytes,
    pos: int,
    end: int,
    python_only: bool,
    keep_types: bool,
    current_key: str,
) -> Tuple[Any, int]:
    if t == 0x01:
        return _read_double(b, pos, end)
    if t == 0x02:
        return _read_string(b, pos, end, end)
    if t == 0x03:
        return _decode_document(b, pos, end, python_only, keep_types, is_array_doc=False)
    if t == 0x04:
        return _decode_array(b, pos, end, python_only, keep_types)
    if t == 0x06:
        if python_only:
            raise BsonInvalidElementTypeError("undefined not allowed in strict mode")
        return _SKIP, pos
    if t == 0x05:
        length, pos2 = _read_int32(b, pos, end)
        _ensure_available(pos2, 1, end)
        subtype = b[pos2]
        if subtype == 0:
            pos3 = pos2 + 1
            _ensure_available(pos3, length, end)
            data = b[pos3 : pos3 + length]
            return bytes(data), pos3 + length
        if subtype == _META_SUBTYPE and current_key == _META_KEY:
            s, newpos = _decode_binary_maybe_metadata(b, pos, end, python_only)
            return s, newpos
        if python_only:
            raise BsonInvalidBinarySubtypeError("invalid in strict mode")
        if 1 <= subtype <= 9 or 128 <= subtype <= 255:
            pos2 += 1
            _ensure_available(pos2, length, end)
            return _SKIP, pos2 + length
        raise BsonInvalidBinarySubtypeError("invalid binary subtype")
    if t == 0x08:
        _ensure_available(pos, 1, end)
        v = b[pos]
        return bool(v), pos + 1
    if t == 0x09:
        ms, pos = _read_int64(b, pos, end)
        dt = datetime.datetime.fromtimestamp(ms / 1000.0, tz=datetime.timezone.utc)
        return dt, pos
    if t == 0x0A:
        return None, pos
    if t == 0x10:
        return _read_int32(b, pos, end)
    if t == 0x12:
        return _read_int64(b, pos, end)

    if t in (0x7F, 0xFF):
        if python_only:
            raise BsonInvalidElementTypeError("min/max key not allowed in strict mode")
        return _SKIP, pos
    if t == 0x07:
        if python_only:
            raise BsonInvalidElementTypeError("objectid not allowed in strict mode")
        _ensure_available(pos, 12, end)
        return _SKIP, pos + 12
    if t == 0x11:
        if python_only:
            raise BsonInvalidElementTypeError("timestamp not allowed in strict mode")
        _ensure_available(pos, 8, end)
        return _SKIP, pos + 8
    if t == 0x13:
        if python_only:
            raise BsonInvalidElementTypeError("decimal128 not allowed in strict mode")
        _ensure_available(pos, 16, end)
        return _SKIP, pos + 16
    if t == 0x0B:
        if python_only:
            raise BsonInvalidElementTypeError("regex not allowed in strict mode")
        _, pos = _read_cstring(b, pos, end)
        _, pos = _read_cstring(b, pos, end)
        return _SKIP, pos
    if t == 0x0C:
        if python_only:
            raise BsonInvalidElementTypeError("dbpointer not allowed in strict mode")
        _, pos = _read_string(b, pos, end, end)
        _ensure_available(pos, 12, end)
        return _SKIP, pos + 12
    if t == 0x0D:
        if python_only:
            raise BsonInvalidElementTypeError("javascript not allowed in strict mode")
        _, pos = _read_string(b, pos, end, end)
        return _SKIP, pos
    if t == 0x0E:
        if python_only:
            raise BsonInvalidElementTypeError("symbol not allowed in strict mode")
        _, pos = _read_string(b, pos, end, end)
        return _SKIP, pos
    if t == 0x0F:
        if python_only:
            raise BsonInvalidElementTypeError("javascript with scope not allowed in strict mode")
        _, pos = _read_string(b, pos, end, end)
        _, pos = _decode_document(b, pos, end, python_only, keep_types, is_array_doc=False)
        return _SKIP, pos

    raise BsonInvalidElementTypeError(f"unsupported type byte: {t:#x}")
