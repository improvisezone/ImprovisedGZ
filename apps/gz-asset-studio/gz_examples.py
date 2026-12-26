"""Example data-only mods for Generation Zero, built with the ImprovisedGZ Studio packer.

Each example changes a few basic AI/companion attributes in readable ADF
tuning files (ai/tuning/*.aitunec), recompiles them with gz_pack (through
DecaText.compile_adf) and stores the result as a normal mod in ModDev/mods/<name>.

The examples use different game files, so they can all be enabled together.
"""
import io
import os
import tempfile

AUTHOR = 'ImprovisedGZ examples'


def _mul(factor):
    return lambda s: repr(float(s) * factor)


def _const(text):
    return lambda s: text


EXAMPLES = [
    {
        'name': 'example_companion_medic',
        'title': 'Example: Companion Medic Boost',
        'version': '1.0',
        'description': ('Companion heals 4x more health (25 -> 100), twice as often '
                        '(cooldown 1.0 -> 0.5 s), faster (duration 8 -> 4 s) and earlier '
                        '(threshold 60 -> 85). Changes ai/tuning/companion.aitunec.'),
        'files': {
            'ai/tuning/companion.aitunec': {
                'Companion_Settings.heal_amount': _const('100'),
                'Companion_Settings.heal_cooldown': _const('0.5'),
                'Companion_Settings.heal_duration': _const('4.0'),
                'Companion_Settings.heal_threshold': _const('85.0'),
            },
        },
    },
    {
        'name': 'example_scout_damage_x2',
        'title': 'Example: Scout Damage x2',
        'version': '1.0',
        'description': ('Scout machines do 2x damage (machine_damage_multiplier 1.0 -> 2.0). '
                        'Changes ai/tuning/scout.aitunec.'),
        'files': {
            'ai/tuning/scout.aitunec': {
                'Machine_Settings.machine_damage_multiplier': _const('2.0'),
            },
        },
    },
    {
        'name': 'example_hunter_jumps',
        'title': 'Example: No Hunter Jump Attacks',
        'version': '1.0',
        'description': ('Hunters (classes A-D) never use melee jump attacks: all three jump '
                        'attack chances are set to 0.0. Changes '
                        'ai/tuning/hunter_class_a/b/c/d.aitunec.'),
        'files': {
            'ai/tuning/hunter_class_a.aitunec': {
                'Hunter_Attack_Settings.melee_jump_attack_chance_suppressor': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_flanker': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_backsteper': _const('0.0'),
            },
            'ai/tuning/hunter_class_b.aitunec': {
                'Hunter_Attack_Settings.melee_jump_attack_chance_suppressor': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_flanker': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_backsteper': _const('0.0'),
            },
            'ai/tuning/hunter_class_c.aitunec': {
                'Hunter_Attack_Settings.melee_jump_attack_chance_suppressor': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_flanker': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_backsteper': _const('0.0'),
            },
            'ai/tuning/hunter_class_d.aitunec': {
                'Hunter_Attack_Settings.melee_jump_attack_chance_suppressor': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_flanker': _const('0.0'),
                'Hunter_Attack_Settings.melee_jump_attack_chance_backsteper': _const('0.0'),
            },
        },
    },
    {
        'name': 'example_rc_signal_range_x2',
        'title': 'Example: Remote Control Range x2',
        'version': '1.0',
        'description': ('Remote control signal range x2: maximum 300 -> 600 and warning '
                        '250 -> 500. Changes ai/tuning/rc_tick.aitunec.'),
        'files': {
            'ai/tuning/rc_tick.aitunec': {
                'RcTickSettings.maximum_signal_range': _mul(2.0),
                'RcTickSettings.warning_signal_range': _mul(2.0),
            },
        },
    },
]


def _apply_leaf_edits(text, edits):
    """Replace leaf values in the instances section of a readable ADF dump.

    edits maps 'Struct.field' paths to a function that takes the old value text
    and returns the new value text. Returns (new_text, {path: (old, new)}).
    """
    idx = text.find('--------instances')
    if idx < 0:
        raise RuntimeError('Readable ADF text has no instances section.')
    head = text[:idx]
    lines = text[idx:].split('\n')
    out = []
    stack = []
    applied = {}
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
                    applied[path] = (old, new)
                    continue
        out.append(line)
    return head + '\n'.join(out), applied


def _verify_compiled(deca, blob, expected):
    """Decode compiled bytes again and check that each node holds its new value."""
    from deca.ff_adf import Adf
    from deca.file import ArchiveFile
    adf = Adf()
    with ArchiveFile(io.BytesIO(blob)) as fp:
        adf.deserialize(fp, deca.adf_db.type_map_def)
    dump = adf.dump_to_string(deca.vfs)
    idx = dump.find('--------instances')
    lines = dump[idx:].split('\n')
    stack = []
    got = {}
    for line in lines:
        s = line.strip()
        ind = len(line) - len(line.lstrip(' '))
        if s.startswith('instances\t') or s == '--------instances':
            stack = []
            continue
        if s and not s.startswith('#') and s not in ('{', '}', '[', ']') and \
                s.endswith(':') and '  # ' not in s:
            while stack and stack[-1][0] >= ind:
                stack.pop()
            stack.append((ind, s[:-1]))
            continue
        if s and not s.startswith('#') and s not in ('{', '}', '[', ']'):
            path = '.'.join(k for _, k in stack)
            if path in expected:
                got[path] = s.split('  # ', 1)[0].strip()
    bad = []
    for path, (old, new) in expected.items():
        if got.get(path) != new:
            bad.append('%s: got %r, want %r' % (path, got.get(path), new))
    if bad:
        raise RuntimeError('Compiled file check failed: ' + '; '.join(bad))


def build_example_mods(deca, store, log=None):
    """Create or refresh all example mods in the ModStore.

    deca: gz_backends.DecaText (opened DECA database)
    store: gz_mods.ModStore
    log: optional callable(text)
    Returns list of (mod_name, file_count, value_edit_count).
    """
    results = []
    log = log or (lambda _t: None)
    for ex in EXAMPLES:
        name = ex['name']
        if os.path.isdir(store.mod_path(name)):
            meta = {}
            try:
                meta = store.load_meta(name)
            except Exception:
                pass
            meta.update({'name': name, 'title': ex['title'], 'version': ex['version'],
                         'author': AUTHOR, 'description': ex['description']})
            store.save_meta(name, meta)
            log('Updated meta: ' + name)
        else:
            store.create_mod(name, ex['title'], ex['version'], AUTHOR, ex['description'])
            log('Created mod: ' + name)
        total_ops = 0
        for rel, edits in ex['files'].items():
            base = deca.dump(rel, 'adf')
            new_text, applied = _apply_leaf_edits(base, edits)
            missing = [p for p in edits if p not in applied]
            if missing:
                raise RuntimeError('%s: field not found or value unchanged: %s' % (rel, ', '.join(missing)))
            blob, ops = deca.compile_adf(rel, new_text)
            if ops != len(applied):
                raise RuntimeError('%s: compiled %d edits, expected %d' % (rel, ops, len(applied)))
            _verify_compiled(deca, blob, applied)
            fd, tmp = tempfile.mkstemp(suffix='.aitunec', prefix='gz_example_')
            try:
                with os.fdopen(fd, 'wb') as f:
                    f.write(blob)
                store.add_file(name, tmp, rel)
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            total_ops += ops
            log('  %s: %d value edit(s), %d bytes' % (rel, ops, len(blob)))
        results.append((name, len(ex['files']), total_ops))
    return results
