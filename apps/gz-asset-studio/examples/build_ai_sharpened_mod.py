"""Smarter Machines mod builder for Generation Zero (data-only, dropzone).

What it changes in the 28 enemy machine tuning files (ai/tuning/*.aitunec):

1. Memory: Machine_Settings.check_last_seen_heard x1.5 (machines keep
   searching / checking the last seen or heard position longer).
2. Aim: Machine_Settings.ranged_weapon_aim_prediction_multiplier +0.15
   (capped at 1.0), so ranged machines lead moving targets a bit better.
3. Cooldowns: Machine_Settings.melee_weapon_cooldown and
   support_weapon_cooldown x0.85 (positive values only).
4. Wolf only: WolfSettings.chance_reposition 0.2 -> 0.3.
5. Harvester only: HarvesterSettings.reinforce_delay x0.8.
6. Dreadnought only: DreadnoughtAttackSettings.attack_cooldown x0.85.

Damage, health, movement speed, jump attacks, companion and RC tuning are not
changed. The original file is the base; only values are patched; the compiled
binary is decoded again and checked; the result is stored as a normal mod in
ModDev/mods/ai_sharpened. Nothing is written to the game archives.

Rebuild with:
  cache\\venv-deca\\Scripts\\python.exe apps\\gz-asset-studio\\examples\\build_ai_sharpened_mod.py
"""
import io
import os
import sys
import tempfile

AUTHOR = 'ImprovisedGZ'
MOD_NAME = 'ai_sharpened'
TITLE = 'Smarter Machines (Sharpened AI)'
VERSION = '1.0'
DESCRIPTION = (
    'Machines think and react a bit sharper without changing their identity: memory of last seen/heard '
    'positions x1.5, ranged aim leads moving targets better (+0.15, cap 1.0), melee and support weapon '
    'cooldowns x0.85, wolves reposition more often (0.2 -> 0.3), harvesters call reinforcements sooner '
    '(delay x0.8), dreadnought attack cooldown x0.85. Damage, health, speed and jump attacks are '
    'unchanged. Changes 28 ai/tuning/*.aitunec machine files.'
)

MACHINE_FILES = [
    'scout',
    'skirmisher_class_a', 'skirmisher_class_b', 'skirmisher_class_c', 'skirmisher_class_d',
    'hunter_class_a', 'hunter_class_b', 'hunter_class_c', 'hunter_class_d',
    'lynx_class_a', 'lynx_class_b', 'lynx_class_c',
    'firebird_class_a', 'firebird_class_b', 'firebird_class_c', 'firebird_class_r1',
    'wolf_class_a', 'wolf_class_b', 'wolf_class_c',
    'harvester_class_a', 'harvester_class_b', 'harvester_class_c', 'harvester_class_d',
    'dreadnought_class_a', 'dreadnought_class_b', 'dreadnought_class_c',
    'dreadnought_class_d', 'dreadnought_class_r1',
]


def _fmt(v):
    return repr(round(float(v), 2))


def _mul(factor):
    def fn(s):
        v = float(s)
        if v <= 0.0:
            return s
        return _fmt(v * factor)
    return fn


def _memory(s):
    return _fmt(float(s) * 1.5)


def _lead(s):
    v = round(float(s) + 0.15, 2)
    return _fmt(min(1.0, v))


def _reposition(s):
    v = round(float(s) + 0.1, 2)
    return _fmt(min(1.0, v))


GLOBAL_EDITS = {
    'Machine_Settings.check_last_seen_heard': _memory,
    'Machine_Settings.ranged_weapon_aim_prediction_multiplier': _lead,
    'Machine_Settings.melee_weapon_cooldown': _mul(0.85),
    'Machine_Settings.support_weapon_cooldown': _mul(0.85),
}


def edits_for(name):
    edits = dict(GLOBAL_EDITS)
    if name.startswith('wolf_'):
        edits['WolfSettings.chance_reposition'] = _reposition
    if name.startswith('harvester_'):
        edits['HarvesterSettings.reinforce_delay'] = _mul(0.8)
    if name.startswith('dreadnought_'):
        edits['DreadnoughtAttackSettings.attack_cooldown'] = _mul(0.85)
    return edits


def apply_edits(text, edits):
    """Replace leaf values in the instances section. Returns (new_text, changed)."""
    import gz_examples
    idx = text.find('--------instances')
    if idx < 0:
        raise RuntimeError('Readable ADF text has no instances section.')
    head = text[:idx]
    lines = text[idx:].split('\n')
    out = []
    stack = []
    changed = 0
    seen_paths = set()
    for line in lines:
        s = line.strip()
        ind = len(line) - len(line.lstrip(' '))
        if s.startswith('instances\t') or s == '--------instances':
            stack = []
            out.append(line)
            continue
        if s and not s.startswith('#') and s not in ('{', '}', '[', ']') and \
                s.endswith(':') and '  # ' not in s:
            while stack and stack[-1][0] >= ind:
                stack.pop()
            stack.append((ind, s[:-1]))
            out.append(line)
            continue
        if s and not s.startswith('#') and s not in ('{', '}', '[', ']'):
            path = '.'.join(k for _, k in stack)
            fn = edits.get(path)
            if fn is not None:
                old = s.split('  # ', 1)[0].strip()
                new = fn(old)
                if new is not None and new != old:
                    comment = ''
                    if '  # ' in line:
                        comment = '  # ' + line.split('  # ', 1)[1]
                    out.append(' ' * ind + new + comment)
                    changed += 1
                    seen_paths.add(path)
                    continue
        out.append(line)
    if not changed:
        raise RuntimeError('No value was edited.')
    return head + '\n'.join(out), seen_paths


def parse_instances(text):
    """Return {struct: {field: value_or_list}} from the instances section."""
    idx = text.find('--------instances')
    lines = text[idx:].split('\n')
    stack = []
    out = {}
    arr = None
    for line in lines:
        s = line.strip()
        ind = len(line) - len(line.lstrip(' '))
        if not s or s.startswith('#') or s.startswith('instances'):
            continue
        if s == '{':
            continue
        if s == '}':
            arr = None
            if stack:
                stack.pop()
            continue
        if s == '[':
            arr = []
            stack[-1] = (stack[-1][0], stack[-1][1], arr)
            out.setdefault(stack[-2][1], {})[stack[-1][1]] = arr
            continue
        if s == ']':
            arr = None
            continue
        if s.endswith(':'):
            while stack and stack[-1][0] >= ind:
                stack.pop()
            stack.append((ind, s[:-1], None))
            continue
        val = s.split('  # ', 1)[0].strip()
        names = [e[1] for e in stack]
        if arr is not None:
            arr.append(val)
        elif len(names) >= 2:
            out.setdefault(names[-2], {})[names[-1]] = val
    return out


def _expected_after(parsed, edits):
    exp = {}
    for path, fn in edits.items():
        sec, field = path.split('.', 1)
        if sec not in parsed or field not in parsed[sec]:
            raise RuntimeError('Field missing in source file: ' + path)
        old = parsed[sec][field]
        if isinstance(old, list):
            new = [fn(v) for v in old]
        else:
            new = fn(old)
        exp[path] = new
    return exp


def decode_blob(deca, blob):
    from deca.ff_adf import Adf
    from deca.file import ArchiveFile
    adf = Adf()
    with ArchiveFile(io.BytesIO(blob)) as fp:
        adf.deserialize(fp, deca.adf_db.type_map_def)
    return adf.dump_to_string(deca.vfs)


def build_ai_sharpened_mod(deca, store, log=None):
    """Build (or refresh) the Smarter Machines mod in the ModStore.

    Returns (file_count, value_edit_count).
    """
    log = log or (lambda _t: None)
    if os.path.isdir(store.mod_path(MOD_NAME)):
        meta = {}
        try:
            meta = store.load_meta(MOD_NAME)
        except Exception:
            pass
        meta.update({'name': MOD_NAME, 'title': TITLE, 'version': VERSION,
                     'author': AUTHOR, 'description': DESCRIPTION})
        store.save_meta(MOD_NAME, meta)
        log('Updated meta: ' + MOD_NAME)
    else:
        store.create_mod(MOD_NAME, TITLE, VERSION, AUTHOR, DESCRIPTION)
        log('Created mod: ' + MOD_NAME)

    files = 0
    total_ops = 0
    for name in MACHINE_FILES:
        rel = 'ai/tuning/%s.aitunec' % name
        base_text = deca.dump(rel, 'adf')
        parsed = parse_instances(base_text)
        edits = edits_for(name)
        expected = _expected_after(parsed, edits)
        new_text, seen = apply_edits(base_text, edits)
        missing = []
        for path, want in expected.items():
            sec, field = path.split('.', 1)
            old = parsed[sec][field]
            changed_here = any(a != b for a, b in zip(old, want)) if isinstance(old, list) else old != want
            if changed_here and path not in seen:
                missing.append(path)
        if missing:
            raise RuntimeError('%s: field not edited: %s' % (rel, ', '.join(missing)))
        blob, ops = deca.compile_adf(rel, new_text)
        got = parse_instances(decode_blob(deca, blob))
        bad = []
        for path, want in expected.items():
            sec, field = path.split('.', 1)
            have = got.get(sec, {}).get(field)
            if isinstance(want, list):
                if have is None or [round(float(x), 2) for x in have] != [round(float(x), 2) for x in want]:
                    bad.append('%s: got %r want %r' % (path, have, want))
            elif round(float(have), 2) != round(float(want), 2):
                bad.append('%s: got %r want %r' % (path, have, want))
        if bad:
            raise RuntimeError('%s: compiled value check failed: %s' % (rel, '; '.join(bad)))
        # Guard: all other parsed sections must keep the same values.
        for sec, fields in parsed.items():
            if sec == 'RcTickSettings':
                continue
            for field, old in fields.items():
                path = sec + '.' + field
                if path in edits:
                    continue
                if got.get(sec, {}).get(field) != old:
                    raise RuntimeError('%s: unexpected change at %s' % (rel, path))
        fd, tmp = tempfile.mkstemp(suffix='.aitunec', prefix='gz_ai_sharp_')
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
        total_ops += ops
        log('  %s: %d value edit(s), %d bytes' % (rel, ops, len(blob)))

    log('Total: %d file(s), %d value edit(s)' % (files, total_ops))
    return files, total_ops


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
    build_ai_sharpened_mod(deca, store, log=lambda t: print(t, flush=True))


if __name__ == '__main__':
    main()
