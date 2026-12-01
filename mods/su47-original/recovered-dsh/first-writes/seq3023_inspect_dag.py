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
        if size < 4 or offset + size > end:
            return
        yield kind, offset + 8, offset + size
        offset += size


def walk(data, start, end, depth=0, out=None, counters=None):
    for kind, body_start, body_end in chunks(data, start, end):
        if kind == DAG_NODE_DATA and body_end - body_start >= 8:
            node_id, parent_id, name_len = struct.unpack_from('<HHI', data, body_start)
            name = data[body_start + 8:body_start + 8 + name_len].decode('utf8', 'replace')
            out.append((depth, node_id, parent_id, name))
            counters['nodes'] += 1
            # children of this node live in a nested chunk list right after the name
            walk(data, body_start + 8 + name_len, body_end, depth + 1, out, counters)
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
