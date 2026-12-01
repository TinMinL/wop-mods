"""Build a local J-16 experiment from the stock or v2.3.1 belly model.

The donor rail meshes already exist in the local aircraft. Only their skeleton
translations are changed. The input GRP is opened read-only.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
from zipfile import ZipFile

STOCK = '2efd29f8fe517fb01696ec0617b03f644495df94e11e01d2c71605ecdd822ed0'
BELLY = '3a6640f17f7ab67a3c7992c4100da549fc8ec600110101348d5ee54bf54fc4b8'
SKELETON_SIZE = 134800
NODE_SIZE = 160
SIDES = {
    5: ('twin_pylon_1', 'twin_pylon_1_pft15_launcher_', ('l', 'r'), 'pylon_9'),
    8: ('twin_pylon_8', 'twin_pylon_8_ch_pft15_launcher_', ('2', '1'), 'pylon_10'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def u32(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def resources(stream):
    header = stream.read(16)
    require(header[:4] == b'GRP2', 'Expected GRP2 model archive')
    size = u32(header, 8)
    require(64 <= size < 16 * 1024 * 1024, 'Unexpected GRP2 table size')
    header += stream.read(size)
    table, count = struct.unpack_from('<II', header, 16)
    resource_table, resource_count = struct.unpack_from('<II', header, 32)
    names = []
    for i in range(count):
        start = u32(header, table + 4*i)
        names.append(header[start:header.index(0, start)].decode('ascii'))
    entries = [struct.unpack_from('<IIHH', header, resource_table + 12*i)
               for i in range(resource_count)]
    return {
        names[rid]: (kind, offset, entries[i+1][1] - offset)
        for i, (kind, offset, rid, _) in enumerate(entries[:-1])
        if names[rid] in ('j_16', 'j_16_skeleton')
    }


@dataclass(frozen=True)
class Node:
    index: int
    parent: int
    xyz: tuple


def nodes(chunk):
    require(len(chunk) == SKELETON_SIZE and u32(chunk, 4) == 755, 'Unexpected J-16 skeleton')
    result = {}
    for index in range(755):
        offset = 8 + NODE_SIZE * index
        pointer = 8 + u32(chunk, offset+152)
        require(8+755*NODE_SIZE <= pointer < len(chunk), 'Invalid node name pointer')
        name = chunk[pointer:chunk.index(0, pointer)].decode('ascii')
        parent = u32(chunk, offset+144)
        require(name not in result and (index == 0 or parent % NODE_SIZE == 0),
                'Unexpected skeleton hierarchy')
        result[name] = Node(index, -1 if index == 0 else parent//NODE_SIZE,
                            struct.unpack_from('<3f', chunk, offset+112))
    return result


def rigid_meshes(model):
    """Read mesh sizes from the four render LOD tables, skipping compressed vertices."""
    require(struct.unpack_from('<5I', model) == (136, 0xffffffff, 0xffffffff, 5, 0xc0000120),
            'Unexpected J-16 DynModel header')
    header = 24+(u32(model, 20)&0xffffff)
    require((u32(model, header),u32(model, header+4)) == (72,4), 'Unexpected LOD header')
    lod_table = header+72
    scene_size_offset = lod_table+4*16
    scene = scene_size_offset+4
    pointers, count = struct.unpack_from('<II', model, scene)
    names = []
    for i in range(count):
        start = scene+struct.unpack_from('<Q', model, scene+pointers+i*8)[0]
        require(scene+32 <= start < scene+pointers, 'Bad render node name pointer')
        names.append(model[start:model.index(0,start)].decode('ascii'))
    pos = scene+u32(model,scene_size_offset)
    result = []
    for level in range(4):
        header_bytes = struct.unpack_from('<Q', model,lod_table+level*16)[0]
        n = u32(model,pos+4)
        require(u32(model,pos)==32 and 32+n*32<=header_bytes, 'Bad rigid render table')
        meshes = {}
        mesh_total = 0
        for i in range(n):
            row = pos+32+i*32
            mesh_bytes = struct.unpack_from('<Q', model,row)[0]
            node = u32(model,row+24)
            require(node < len(names) and 40 <= mesh_bytes <= 1024*1024, 'Bad rigid mesh record')
            mesh_total += mesh_bytes
            meshes[names[node]] = mesh_bytes
        result.append(meshes)
        pos += header_bytes+mesh_total
    return result


def relocate(chunk, lods):
    require(sha(chunk) in (STOCK, BELLY), 'Model is neither stock nor the v2.3.1 belly version')
    source = nodes(chunk)
    by_index = {node.index:name for name,node in source.items()}
    output = bytearray(chunk)
    evidence = {}
    for slot, (family, rail, suffixes, anchor) in SIDES.items():
        render_nodes = [
            name for name in source if re.fullmatch(re.escape(rail)+r'[12](?:_[0-9]+)?',name)
        ]
        require(len(render_nodes)==22 and all(lods[0].get(name,0)>40 for name in render_nodes),
                f'Slot {slot} does not have two complete visible rails in the near model')
        # Reuse the rendered rail subtrees. These mounts are separate from the
        # PL-12 carrier subtrees that v2.3.1 puts on the belly.
        # Right-side support node names omit "ch_"; left names end in "_l/r".
        support = f'{family}_pft15_launcher_'
        roots = [support+s for s in suffixes]
        emitters = [f'{family}_ch_pl15_missile_{n}_real' for n in ('1','2')]
        move = set(roots)
        for name, node in source.items():
            parent = node.parent
            while parent > 0:
                parent_name = by_index[parent]
                if parent_name in roots:
                    move.add(name)
                    break
                parent = source[parent_name].parent
        require(set(render_nodes+emitters) <= move, 'Rail mesh or firing point escapes its subtree')
        require(not move.intersection({family, f'{family}_pl12_launcher_1', f'{family}_pl12_launcher_2'}),
                'Wing relocation would move the belly model')
        require(all(source[r].parent==0 for r in roots), 'Rail parent is not aircraft root')
        midpoint = tuple(sum(source[n].xyz[k] for n in emitters)/2 for k in range(3))
        anchor_xyz = source[anchor+'_ch_pl15_missile_real'].xyz
        delta = tuple(a-b for a,b in zip(anchor_xyz,midpoint))
        for name in move:
            node = source[name]
            offset = 8+node.index*NODE_SIZE
            struct.pack_into('<3f',output,offset+112,*(a+b for a,b in zip(node.xyz,delta)))
            if name in roots:
                local = struct.unpack_from('<3f',chunk,offset+48)
                struct.pack_into('<3f',output,offset+48,*(a+b for a,b in zip(local,delta)))
        evidence[str(slot)] = {
            'fixture':anchor, 'target':anchor_xyz, 'translatedNodes':sorted(move),
            'renderNodes':sorted(render_nodes), 'railRoots':roots,
            'meshRecordsByLod':[sum(level.get(n,0)>40 for n in render_nodes) for level in lods],
            'emitters':emitters,
        }
    final = nodes(output)
    for side in evidence.values():
        side['emitterPositions']=[final[n].xyz for n in side['emitters']]
        a,b=side['emitterPositions']
        require(0.56 < abs(a[2]-b[2]) < 0.57 and math.dist(a,b)<0.57, 'Bad pair spacing')
    left = sorted(evidence['5']['emitterPositions'], key=lambda v:abs(v[2]))
    right = sorted(evidence['8']['emitterPositions'], key=lambda v:abs(v[2]))
    require(all(math.dist(a,(b[0],b[1],-b[2])) < 0.001 for a,b in zip(left,right)),
            'Mirrored emitters do not align')
    return bytes(output),evidence


def read_model(archive):
    with archive.open('rb') as f:
        entries = resources(f)
        kind,offset,size = entries['j_16_skeleton']
        require((kind,size)==(0x56f81b6d,SKELETON_SIZE), 'Unsupported skeleton format')
        f.seek(offset)
        chunk=f.read(size)
        kind,model_at,model_size=entries['j_16']
        require(kind==0xb4b7d9c4 and 3_000_000 < model_size < 8_000_000, 'Unexpected model resource')
        f.seek(model_at)
        lods=rigid_meshes(f.read(model_size))
    return offset,chunk,lods


def build_copy(source, destination, belly_patch=None):
    require(not destination.exists() and source.resolve()!=destination.resolve(),
            'Destination must be a new GRP, never the input archive')
    offset,chunk,lods=read_model(source)
    require(sha(chunk) in (STOCK,BELLY), 'Unsupported source bone hash')
    layout = chunk
    if belly_patch is not None:
        require(sha(belly_patch)==BELLY,'Wrong v2.3.1 belly patch hash')
        layout=belly_patch
    changed,details=relocate(layout,lods)
    destination.parent.mkdir(parents=True,exist_ok=True)
    handle,temp=tempfile.mkstemp(dir=destination.parent,prefix='wing-model-',suffix='.tmp')
    os.close(handle)
    temp=Path(temp)
    try:
        shutil.copyfile(source,temp)
        with temp.open('r+b') as f:
            f.seek(offset)
            require(f.read(SKELETON_SIZE)==chunk,'Source changed during copy')
            f.seek(offset)
            f.write(changed)
            f.flush()
            os.fsync(f.fileno())
        with source.open('rb') as a,temp.open('rb') as b:
            for stop in (offset,source.stat().st_size):
                while a.tell()<stop:
                    count=min(stop-a.tell(),1024*1024)
                    require(a.read(count)==b.read(count),'Bytes outside J-16 skeleton changed')
                if stop==offset:
                    a.seek(SKELETON_SIZE,1)
                    require(b.read(SKELETON_SIZE)==changed,'Skeleton read-back failed')
        temp.rename(destination)
    finally:
        temp.unlink(missing_ok=True)
    return {'sourceChunkSha256':sha(chunk),'resultChunkSha256':sha(changed),
            'bellyPreserved':sha(layout)==BELLY,'skeletonOffset':offset,'slots':details}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--belly-from',type=Path,help='Read the 2.3.1 belly patch from the original ZIP')
    args=parser.parse_args()
    patch=None
    if args.belly_from:
        with ZipFile(args.belly_from) as bundle:
            patch=bundle.read('机腹模型工具/after.bin')
    print(json.dumps(build_copy(args.source,args.destination,patch),ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
