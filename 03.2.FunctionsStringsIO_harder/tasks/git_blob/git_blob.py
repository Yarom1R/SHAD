from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import zlib

class BlobType(Enum):
    """Helper class for holding blob type"""
    COMMIT = b'commit'
    TREE = b'tree'
    DATA = b'blob'

    @classmethod
    def from_bytes(cls, type_: bytes) -> 'BlobType':
        for member in cls:
            if member.value == type_:
                return member
        assert False, f'Unknown type {type_.decode("utf-8")}'


@dataclass
class Blob:
    """Any blob holder"""
    type_: BlobType
    content: bytes


@dataclass
class Commit:
    """Commit blob holder"""
    tree_hash: str
    parents: list[str]
    author: str
    committer: str
    message: str


@dataclass
class Tree:
    """Tree blob holder"""
    children: dict[str, Blob]


def read_blob(path: Path) -> Blob:
    with open(path, 'rb') as f:
        compressed = f.read()
    decompressed = zlib.decompress(compressed)

    null_pos = decompressed.find(b'\x00')
    header = decompressed[:null_pos]
    content = decompressed[null_pos + 1:]

    type_str, size_str = header.split(b' ', 1)
    blob_type = BlobType.from_bytes(type_str)

    return Blob(type_=blob_type, content=content)

def traverse_objects(obj_dir: Path) -> dict[str, Blob]:
    blobs = {}
    for subdir in obj_dir.iterdir():
        if not subdir.is_dir():
            continue
        for blob_file in subdir.iterdir():
            full_hash = subdir.name + blob_file.name
            blob = read_blob(blob_file)
            blobs[full_hash] = blob
    return blobs

def parse_commit(blob: Blob) -> Commit:
    content = blob.content
    lines = content.split(b'\n')
    
    headers = {}
    message_lines = []
    in_message = False
    
    for line in lines:
        if not line:
            in_message = True
            continue
        if in_message:
            message_lines.append(line)
        else:
            if b' ' in line:
                key, value = line.split(b' ', 1)
                if key == b'parent':
                    if b'parent' not in headers:
                        headers[b'parent'] = []
                    headers[b'parent'].append(value)
                else:
                    headers[key] = value
    
    parents = headers.get(b'parent', [])
    if not isinstance(parents, list):
        parents = [parents]
    
    return Commit(
        tree_hash=headers[b'tree'].decode('utf-8'),
        parents=[p.decode('utf-8') for p in parents],
        author=headers[b'author'].decode('utf-8'),
        committer=headers[b'committer'].decode('utf-8'),
        message=b'\n'.join(message_lines).decode('utf-8')
    )


def parse_tree(blobs: dict[str, Blob], tree_root: Blob, ignore_missing: bool = True) -> Tree:
    children = {}
    data = tree_root.content
    pos = 0

    while pos < len(data):
        mode_end = data.find(b' ', pos)
        name_end = data.find(b'\x00', mode_end)
        name = data[mode_end+1:name_end]
        hash_bytes = data[name_end+1:name_end+21]
        full_hash = hash_bytes.hex()
        pos = name_end + 21

        if full_hash in blobs:
            children[name.decode('utf-8')] = blobs[full_hash]
        elif not ignore_missing:
            raise KeyError(f"Blob {full_hash} not found")

    return Tree(children=children)

def find_initial_commit(blobs: dict[str, Blob]) -> Commit:
    commits = []
    for blob in blobs.values():
        if blob.type_ == BlobType.COMMIT:
            commit = parse_commit(blob)
            commits.append(commit)

    for commit in commits:
        if not commit.parents:
            return commit
    raise ValueError("No initial commit found")

def search_file(blobs: dict[str, Blob], tree_root: Blob, filename: str) -> Blob:
    if tree_root.type_ != BlobType.TREE:
        raise ValueError("Root must be a tree blob")

    tree = parse_tree(blobs, tree_root)
    if filename in tree.children:
        return tree.children[filename]

    for name, child in tree.children.items():
        if child.type_ == BlobType.TREE:
            result = search_file(blobs, child, filename)
            if result:
                return result
    raise FileNotFoundError(f"File {filename} not found")

