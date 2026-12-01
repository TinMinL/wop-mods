"""Inspect a Dagor .dag: magic, top-level chunks, node names and mesh counts.

Used to verify that all exported LODs keep the same node set.
Usage: python tools/inspect_dag.py <file.dag> [more.dag ...]
"""
import struct
import sys
from pathlib import Path

MAGIC = 0x1A474144
DAG_NODE_DATA = 2
DAG_NODE_OBJ = 4


def chunks(data, offset, end):
    while offset + 8 <= end:
        size, kind = struct.unpack_from('<II', data, offset)
        total = size + 4          # declared size excludes its own 4-byte length field
        if size < 4 or offset + total > end:
            return
        yield kind, offset + 8, offset + total
        offset += total


def walk(data, start, end, depth=0, out=None, counters=None):
    for kind, body_start, body_end in chunks(data, start, end):
        if kind == DAG_NODE_DATA and body_end - body_start >= 8:
            counters['nodes'] += 1
            if body_end - body_start > 12:
                raw = data[body_start + 8:body_start + 40]
                name = raw.split(b'\x00')[0].decode('latin-1', 'replace')
                out.append((depth, 0, 0, name))
            walk(data, body_start + 9, body_end, depth + 1, out, counters)
        elif kind == DAG_NODE_OBJ:
            counters['objs'] += 1
        else:
            walk(data, body_start, body_end, depth, out, counters)


def inspect(path):
    data = Path(path).read_bytes()
    magic = struct.unpack_from('<I', data, 0)[0]
    if magic != MAGIC:
        raise SystemExit(f'{path}: not a DAG (magic {magic:08x})')
    out, counters = [], {'nodes': 0, 'objs': 0}
    walk(data, 4, len(data), 0, out, counters)
    names = [n[3] for n in out]
    return names, counters['objs'], len(data)


def main(argv):
    if not argv:
        raise SystemExit(__doc__)
    reference = None
    for path in argv:
        names, objs, size = inspect(path)
        print(f'{Path(path).name}: {size} bytes, nodes={len(names)}, meshObjects={objs}')
        if reference is None:
            reference = set(names)
            print('  nodes:', ', '.join(names))
        else:
            missing = reference - set(names)
            extra = set(names) - reference
            print(f'  same node set: {not missing and not extra}'
                  + (f'  missing={sorted(missing)}' if missing else '')
                  + (f'  extra={sorted(extra)}' if extra else ''))


if __name__ == '__main__':
    main(sys.argv[1:])
