"""Friendly Robot Faction mod builder for Generation Zero (data-only, dropzone).

What it changes (all inside machine character entity files, .epe = RTPC):

1. Faction: the root `faction` of every enemy machine loadout is changed from
   FNIX (2) or Soviet (5) to Player (0).  In settings/factions.bin the Player
   faction is friendly to Neutral/Resistance/Civilian/Player and hostile only
   to FNIX, so machines spawned with faction 0 are friendly to the player and
   fight FNIX.  (This is the same faction the game's hacking graph
   `graphs/enemy_set_faction` switches a machine to.)

2. Green eyes: the red emissive light colours in those entity files (the
   machine eye / optic lights) are changed to green, and the orange lens
   light colour shared by skirmisher / scout / wolf / harvester is changed to
   green as well.  The wolf eye diffuse texture is not edited: its top mips
   live outside the .ddsc and the packer would upscale the small stored mip.

Safety: the original files are the base; only values are patched, the
compiled binary is decoded again and checked, and the result is stored as a
normal mod in ModDev/mods/gz_friendly_robot_faction.  Nothing is written to
the game archives.

Rebuild with:
  cache\\venv-deca\\Scripts\\python.exe apps\\gz-asset-studio\\examples\\build_friendly_robot_mod.py
"""
import os
import re
import sys
import tempfile

AUTHOR = 'ImprovisedGZ friendly robot mod'
MOD_NAME = 'gz_friendly_robot_faction'
TITLE = 'Friendly Robot Faction (green eyes)'
VERSION = '1.0'
DESCRIPTION = (
    'All enemy machines spawn as Player faction (friendly to the player, hostile to FNIX) '
    'and their eye / optic lights glow green instead of red. '
    'Changes editor/entities/characters/machines/*/*.epe.'
)

GREEN = (0.07, 0.78, 0.12)

_FAC_RE = re.compile(
    r'^(?P<ind>[ ]*)(?P<pre>.*"faction"\[[^\]]+\] 0x[0-9a-f]+ 0x01 u32\s+= @\S+\(\s*\d+\) )'
    r'(?P<val>\d+)(?P<rest>\s+\(0x[0-9a-f]+\)\s*)$')
_COL_RE = re.compile(
    r'^(?P<ind>[ ]*)(?P<pre>.*"color"\[[^\]]+\] 0x[0-9a-f]+ 0x0[56] vec(?P<n>[34])\s+= @\S+\(\s*\d+\) \[)'
    r'(?P<val>[^\]]+)(?P<rest>\].*)$')

SKIP_DIRS = {'corpse', 'weapons'}
SKIP_NAME_RE = re.compile(
    r'^(comp_|equipment_rc_tick|machine_weapon|machine_ammo|.*_control\.epe$|.*egg.*|.*spawner|harvester_gas_drop)')


def _green_vec(n):
    # the regex already keeps the opening '[' in the prefix group
    vals = list(GREEN) + ([1.0] if n == 4 else [])
    return ', '.join(repr(v) for v in vals)


def _light_kind(vals):
    """Classify a light colour that belongs to a machine eye / optic lens."""
    if len(vals) < 3:
        return None
    r, g, b = vals[0], vals[1], vals[2]
    if r > 0.30 and g < 0.13 and b < 0.13:
        return 'red'
    # shared optic-lens light used by skirmisher / scout / wolf / harvester
    if r > 0.60 and 0.30 < g < 0.60 and b < 0.20:
        return 'lens'
    return None


def apply_edits(text):
    """Return (new_text, applied) for one decoded .epe RTPC dump."""
    lines = text.split('\n')
    out = []
    applied = {'faction': None, 'colors': []}
    for line in lines:
        m = _FAC_RE.match(line)
        if m and len(m.group('ind')) == 8 and m.group('val') in ('2', '5'):
            # root character faction -> Player (0)
            out.append('%s%s0 (0x00000000)' % (m.group('ind'), m.group('pre')))
            applied['faction'] = int(m.group('val'))
            continue
        m = _COL_RE.match(line)
        if m:
            try:
                vals = [float(x.strip()) for x in m.group('val').split(',')]
            except ValueError:
                vals = None
            if vals is not None:
                kind = _light_kind(vals)
                if kind:
                    n = int(m.group('n'))
                    out.append('%s%s%s%s' % (m.group('ind'), m.group('pre'), _green_vec(n), m.group('rest')))
                    applied['colors'].append((kind, m.group('val').strip()))
                    continue
        out.append(line)
    return '\n'.join(out), applied


def _verify_text(dump, applied):
    """Check the decoded compiled file has Player faction and green colours."""
    if applied['faction'] is not None:
        facs = [l for l in dump.split('\n')
                if len(l) - len(l.lstrip(' ')) == 8 and '"faction"' in l]
        if not facs or ' 0 (0x00000000)' not in facs[0]:
            raise RuntimeError('root faction check failed: %r' % (facs[:1],))
    for kind, old in applied['colors']:
        old_s = '[' + old + ']'
        if old_s in dump:
            raise RuntimeError('old light colour still present: ' + old)
    # at least one green light must exist if any edit was made
    if applied['colors']:
        green_count = 0
        for l in dump.split('\n'):
            if '"color"' in l and 'vec' in l:
                m = re.search(r'= @\S+\(\s*\d+\) \[([^\]]+)\]', l)
                if not m:
                    continue
                try:
                    vals = [float(x.strip()) for x in m.group(1).split(',')]
                except ValueError:
                    continue
                if len(vals) >= 3 and all(abs(vals[i] - GREEN[i]) < 0.01 for i in range(3)):
                    green_count += 1
        if green_count == 0:
            raise RuntimeError('green light colour not found after compile')


def list_machine_epe(deca_root_unpacked):
    base = os.path.join(deca_root_unpacked, 'editor', 'entities', 'characters', 'machines')
    rels = []
    for dp, dn, fn in os.walk(base):
        parts = os.path.relpath(dp, base).replace('\\', '/').split('/')
        if any(p in SKIP_DIRS for p in parts):
            continue
        for f in sorted(fn):
            if not f.endswith('.epe') or SKIP_NAME_RE.match(f):
                continue
            full = os.path.join(dp, f)
            rels.append(os.path.relpath(full, deca_root_unpacked).replace('\\', '/'))
    rels.sort()
    return rels


def build_friendly_robot_mod(deca, store, log=None):
    """Build (or refresh) the friendly robot faction mod in the ModStore.

    deca: gz_backends.DecaText (opened DECA database)
    store: gz_mods.ModStore
    Returns (file_count, faction_edits, colour_edits).
    """
    log = log or (lambda _t: None)
    from deca.ff_rtpc import RtpcVisitorDumpToString

    unpacked = os.path.join(store.moddev, 'extracted', 'game-unpacked')
    if not os.path.isdir(unpacked):
        unpacked = os.path.dirname(store.moddev)

    if os.path.isdir(store.mod_path(MOD_NAME)):
        meta = {}
        try:
            meta = store.load_meta(MOD_NAME)
        except Exception:
            pass
        meta.update({'name': MOD_NAME, 'title': TITLE, 'version': VERSION,
                     'author': AUTHOR, 'description': DESCRIPTION})
        store.save_meta(MOD_NAME, meta)
    else:
        store.create_mod(MOD_NAME, TITLE, VERSION, AUTHOR, DESCRIPTION)
        log('Created mod: ' + MOD_NAME)

    rels = list_machine_epe(unpacked)
    log('Machine entity files: %d' % len(rels))
    files = 0
    fac_edits = 0
    col_edits = 0
    for rel in rels:
        base_text = deca.dump(rel, 'rtpc')
        new_text, applied = apply_edits(base_text)
        if applied['faction'] is None and not applied['colors']:
            log('  skip (no matching values): ' + rel)
            continue
        blob, ops = deca.compile_rtpc(rel, new_text)
        dump = RtpcVisitorDumpToString(deca.vfs)
        dump.visit(blob)
        _verify_text(dump.result(), applied)
        fd, tmp = tempfile.mkstemp(suffix='.epe', prefix='gz_friendly_')
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(blob)
            store.add_file(MOD_NAME, tmp, rel)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        files += 1
        if applied['faction'] is not None:
            fac_edits += 1
        col_edits += len(applied['colors'])
        log('  %s: faction %s, %d light colour(s), %d value edit(s), %d bytes' % (
            rel, applied['faction'], len(applied['colors']), ops, len(blob)))

    log('Total: %d file(s), %d faction edit(s), %d colour edit(s)' % (files, fac_edits, col_edits))
    return files, fac_edits, col_edits


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    studio = os.path.dirname(here)
    root = os.path.dirname(os.path.dirname(studio))
    for p in (studio, os.path.join(studio, 'vendor')):
        if p not in sys.path:
            sys.path.insert(0, p)
    import gz_backends
    import gz_mods
    deca_work = gz_backends.find_deca_work(app_dir=studio, root_dir=root)
    if not deca_work:
        raise SystemExit('DECA work folder not found (cache/deca-work/gz)')
    deca = gz_backends.DecaText(os.path.join(studio, 'vendor'), deca_work)
    store = gz_mods.ModStore(root)
    build_friendly_robot_mod(deca, store, log=lambda t: print(t, flush=True))


if __name__ == '__main__':
    main()
