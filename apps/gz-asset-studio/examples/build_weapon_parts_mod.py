"""Weapon Parts Crafting mod builder for Generation Zero (data-only, dropzone).

Adds every weapon attachment item in the game (sights, muzzle devices,
extended magazines, vision modules) to the crafting station list so the
player can craft all weapon parts at the crafting bench.  Each craftable
entry is a clone of the original equipment item record (same name, item id,
icon, recipe, quality tier, attach slot) taken from the equipment .blo that
owns it, appended to global/equipment/crafting_equipment.blo.

Attachment items already carry their material recipe (`0x26b82335`) and
`crafting_category` 0, which is exactly the layout of the directly craftable
items in crafting_equipment.blo.  The original game already places most of
these items as loot in weapon / equipment boxes (loot tables in
settings/all_loot_crates.lootcrates); the parts that had no recipe entry
(the generic silencer, handgun/hunting muzzle extensions, old sight
variants, etc.) become obtainable through crafting with this mod.

Rebuild with:
  cache/venv-deca/Scripts/python.exe apps/gz-asset-studio/examples/build_weapon_parts_mod.py
"""
import os
import stat
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
if APP not in sys.path:
    sys.path.insert(0, os.path.dirname(APP))

import gz_backends as B  # noqa: E402
import gz_mods as M  # noqa: E402
import gz_rtpc as R  # noqa: E402

MOD_NAME = 'weapon_parts_crafting'
TITLE = 'Weapon Parts Crafting'
VERSION = '1.0'
AUTHOR = 'ImprovisedGZ'
DESCRIPTION = (
    'Makes every weapon attachment (sights, muzzle devices, extended magazines and '
    'vision modules) craftable at the crafting station with its material recipe, quality '
    'tiers included. Adds item records to global/equipment/crafting_equipment.blo; the '
    'game inventory attachment install / gun-building UI is unchanged. Base game loot '
    'tables already drop most attachments in weapon and equipment boxes.'
)

REL_CRAFT = 'global/equipment/crafting_equipment.blo'
REL_EQUIP_DIR = 'global/equipment'
CRAFT_FILES = ('basegame_equipment.blo', 'crafting_equipment.blo')

# Attachment item categories in the equipment records.
ATTACHMENT_CATEGORIES = {
    '2': 'sight',
    '5': 'vision_module',
    '12': 'muzzle',
    '13': 'magazine',
}

H_CLASS = 0x1473b179
H_NAME = 0xd31ab684
H_NAME_HASH = 0x7d3a868c
H_OBJID = 0xcfff8405
H_SLOT = 0x91ae6497
H_CAT = 0x7b40d7a7
H_ITEM = 0xb9b9819e
H_RECIPE = 0x26b82335
H_CRAFT_CAT = 0xf461c40d
H_QUALITY = 0x5f8cd3c1
H_DISPLAY = 0x94142e13
H_RECIPE_OBJ = 0x26b82335


def _sval(node, h):
    p = node.find_prop(h)
    if p is None:
        return None
    v = p.value
    return v.decode('utf-8', 'replace') if isinstance(v, bytes) else v


def _classes(node):
    return _sval(node, H_CLASS)


def collect_attachments(unpacked):
    """Return attachment item records from all equipment .blo files.

    Returns (records, skipped_already_in_crafting) where each record is
    (source_rel, node, info dict).
    """
    equip_dir = os.path.join(unpacked, REL_EQUIP_DIR)
    craft = R.load_file(os.path.join(unpacked, REL_CRAFT))
    craft_names = {_sval(c, H_NAME) for c in craft.root.children}
    craft_iids = {_sval(c, H_ITEM) for c in craft.root.children}
    records = []
    already = 0
    seen = set()
    for fn in sorted(os.listdir(equip_dir)):
        if not fn.endswith('_equipment.blo'):
            continue
        rel = REL_EQUIP_DIR + '/' + fn
        tree = R.load_file(os.path.join(unpacked, rel))
        for c in tree.root.children:
            if _classes(c) != 'CEquipmentItem':
                continue
            if _sval(c, H_SLOT) != 'weapon_attachable':
                continue
            cat = str(_sval(c, H_CAT))
            if cat not in ATTACHMENT_CATEGORIES:
                continue
            name = _sval(c, H_NAME)
            iid = _sval(c, H_ITEM)
            if not name or not iid:
                continue
            key = (name, iid)
            if key in seen:
                continue
            seen.add(key)
            if name in craft_names or iid in craft_iids:
                already += 1
                continue
            records.append((rel, c, {
                'source': fn,
                'name': name,
                'item_id': iid,
                'kind': ATTACHMENT_CATEGORIES[cat],
                'quality': _sval(c, H_QUALITY),
                'recipe': _sval(c, H_RECIPE) or '',
                'display_name': _sval(c, H_DISPLAY) or '',
            }))
    records.sort(key=lambda r: (r[2]['item_id'], r[2]['quality'] if r[2]['quality'] is not None else 0, r[2]['name']))
    return records, already


def build_mod(unpacked, out_dir, log=None):
    """Build the mod into out_dir (a folder holding mod.json + files/).

    Returns a dict with build statistics.
    """
    log = log or (lambda _t: None)
    records, already = collect_attachments(unpacked)
    log('Attachment item records to add: %d (already craftable: %d)' % (len(records), already))
    craft = R.load_file(os.path.join(unpacked, REL_CRAFT))
    max_obj = 0
    used_obj = set()
    for c in craft.root.children:
        p = c.find_prop(H_OBJID)
        if p is not None and isinstance(p.value, int):
            used_obj.add(p.value)
            max_obj = max(max_obj, p.value)
    next_obj = max_obj + 100000
    added = []
    for src_rel, node, info in records:
        clone = node.clone()
        while next_obj in used_obj:
            next_obj += 1
        used_obj.add(next_obj)
        clone.set_prop(H_OBJID, 13, next_obj)
        craft.root.children.append(clone)
        added.append(info)
        p = clone.find_prop(H_CRAFT_CAT)
        if p is None:
            clone.set_prop(H_CRAFT_CAT, 1, 0)
    blob = craft.to_bytes()
    # Self check: re-parse the written bytes and count CEquipmentItem children.
    back = R.Rtpc.from_bytes(blob)
    n_items = sum(1 for c in back.root.children if _classes(c) == 'CEquipmentItem')
    added_names = {a['name'] for a in added}
    got_names = {_sval(c, H_NAME) for c in back.root.children}
    if not added_names <= got_names:
        missing = sorted(added_names - got_names)[:5]
        raise RuntimeError('re-parsed crafting file is missing items: %r' % (missing,))
    if n_items != len(craft.root.children):
        raise RuntimeError('re-parsed item count differs: %d != %d' % (n_items, len(craft.root.children)))

    files_dir = os.path.join(out_dir, 'files')
    mod_json = os.path.join(out_dir, 'mod.json')
    if os.path.isdir(files_dir) or os.path.isfile(mod_json):
        for p in (mod_json, os.path.join(files_dir, REL_CRAFT.replace('/', os.sep))):
            if os.path.isfile(p):
                os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
                os.remove(p)
    os.makedirs(os.path.dirname(os.path.join(files_dir, REL_CRAFT.replace('/', os.sep))), exist_ok=True)
    with open(os.path.join(files_dir, REL_CRAFT.replace('/', os.sep)), 'wb') as f:
        f.write(blob)
    import json
    meta = {
        'name': MOD_NAME,
        'title': TITLE,
        'version': VERSION,
        'author': AUTHOR,
        'description': DESCRIPTION,
    }
    with open(mod_json, 'w', encoding='utf-8') as f:
        json.dump(meta, f, indent=2)
    log('Wrote %s (%d items, %d bytes)' % (REL_CRAFT, n_items, len(blob)))
    kinds = {}
    parts = {}
    for a in added:
        kinds[a['kind']] = kinds.get(a['kind'], 0) + 1
        parts[a['item_id']] = a['kind']
    log('Added by kind: %s ; distinct attachment ids: %d' % (kinds, len(parts)))
    return {
        'added': added,
        'by_kind': kinds,
        'distinct_ids': len(parts),
        'total_items': n_items,
        'bytes': len(blob),
    }


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    studio = os.path.dirname(here)
    root = os.path.dirname(os.path.dirname(studio))
    for p in (studio, os.path.join(studio, 'vendor')):
        if p not in sys.path:
            sys.path.insert(0, p)
    unpacked = os.path.join(root, 'extracted', 'game-unpacked')
    if not os.path.isdir(unpacked):
        raise SystemExit('Unpacked game folder not found: ' + unpacked)
    out_dir = os.path.join(root, 'mods', MOD_NAME)
    res = build_mod(unpacked, out_dir, log=lambda t: print(t, flush=True))
    print('')
    print('{}: {} attachment item records added ({} distinct parts), {} items in crafting list'.format(
        MOD_NAME, len(res['added']), res['distinct_ids'], res['total_items']))
    print('Mod folder:', out_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())
