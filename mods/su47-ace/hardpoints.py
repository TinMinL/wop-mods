"""Remap the stock Su-27SM weapon slots onto the Su-47 model's hardpoint nodes.

The unit BLK we ship is the stock Su-27SM text; its WeaponSlots block names Su-27
mesh/emitter nodes that the Su-47 model does not have, so stores would spawn at
the wrong place (or not at all). Avarik's model exposes:

    pylon_rocket1..4, pylon_bomb1..4   (pylon meshes)
    rocket1..4 (+ rocketN_real)        (missile emitters)
    hatch1..29                         (internal bay doors)
    flare1..flare10                    (countermeasure emitters)

We keep every preset name / weapon blk untouched (so wpcost and the loadout UI
keep working) and only rewrite node + emitter references per slot.
"""
from __future__ import annotations

import re

PYLON_ROCKET = [f'pylon_rocket{i}' for i in range(1, 5)]
PYLON_BOMB = [f'pylon_bomb{i}' for i in range(1, 5)]
EMITTER_ROCKET = [f'rocket{i}' for i in range(1, 5)]

NODE_RE = re.compile(r'node:t="[^"]*"')
EMITTER_RE = re.compile(r'emitter:t="[^"]*"')


def _block_end(text: str, open_index: int) -> int:
    """Return the index just past the matching closing brace."""
    depth = 0
    for pos in range(open_index, len(text)):
        char = text[pos]
        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                return pos + 1
    raise ValueError('unbalanced braces while scanning weapon slots')


def remap_weapon_slots(text: str) -> tuple[str, dict]:
    """Rewrite node/emitter names inside every WeaponSlot of the unit BLK."""
    try:
        slots_start = text.index('WeaponSlots{')
    except ValueError:
        return text, {'slots': 0, 'nodes': 0, 'emitters': 0, 'skipped': 'no WeaponSlots'}
    slots_end = _block_end(text, slots_start + len('WeaponSlots'))

    out = [text[:slots_start]]
    cursor = slots_start
    nodes = emitters = slots = 0
    search = slots_start
    while True:
        slot_start = text.find('WeaponSlot{', search, slots_end)
        if slot_start < 0:
            break
        slot_end = _block_end(text, slot_start + len('WeaponSlot'))
        index = slots
        if index < len(PYLON_ROCKET):
            node = PYLON_ROCKET[index]
            emitter = EMITTER_ROCKET[index]
        else:
            node = PYLON_BOMB[(index - len(PYLON_ROCKET)) % len(PYLON_BOMB)]
            emitter = node
        block = text[slot_start:slot_end]
        preset = re.search(r'name:t="([^"]+)"', block)
        preset_name = preset.group(1).lower() if preset else ''
        if 'common' in preset_name:
            # gun/flare slot: the model has no cannon node, leave it untouched
            out.append(text[cursor:slot_end])
            cursor = slot_end
            search = slot_end
            continue
        block, replaced_nodes = NODE_RE.subn(f'node:t="{node}"', block)
        block, replaced_emitters = EMITTER_RE.subn(f'emitter:t="{emitter}"', block)
        nodes += replaced_nodes
        emitters += replaced_emitters
        slots += 1
        out.append(text[cursor:slot_start])
        out.append(block)
        cursor = slot_end
        search = slot_end
    out.append(text[cursor:])
    result = ''.join(out)
    report = {'slots': slots, 'nodes': nodes, 'emitters': emitters}
    # sanity: the block must still be balanced
    check_start = result.index('WeaponSlots{')
    _block_end(result, check_start + len('WeaponSlots'))
    return result, report


if __name__ == '__main__':
    import json
    import sys
    from pathlib import Path

    source = Path(sys.argv[1])
    text = source.read_text(encoding='utf-8')
    updated, report = remap_weapon_slots(text)
    print(json.dumps(report, ensure_ascii=False))
    if '--write' in sys.argv:
        source.write_text(updated, encoding='utf-8', newline='\n')
