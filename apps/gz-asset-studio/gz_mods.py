"""Mod organizer and safe deploy/undeploy for Generation Zero.

Rules (docs/decisions/0002-dropzone-first-and-safety.md):
- Mods live in <ModDev>/mods/<name>/ with mod.json and files/<VFS path>.
- Deploy copies mod files into <Game>/dropzone/<VFS path> only.
- Every existing dropzone file that is overwritten is backed up first.
- state/mods.json records ownership, hashes, backup paths and enabled flags.
  The ImprovisedGZ Loader DLL reads and writes the same file (version 2), so the
  desktop Mod Manager and the in-game F8 menu share one state.
- Old state files state/deploy.json and state/ingame_mods.txt are read once
  when mods.json does not exist, then mods.json becomes the only state file.
- Undeploy restores backups or removes only files recorded in state.
- Unknown files in dropzone are never deleted.
"""
import datetime
import hashlib
import json
import os
import shutil
import zipfile

MOD_META = 'mod.json'
MOD_FILES = 'files'


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def find_moddev_root(root_dir=None, app_dir=None):
    """Find the ModDev folder from the unpacked root or the app folder."""
    for start in (root_dir, app_dir):
        if not start:
            continue
        here = os.path.abspath(start)
        for _ in range(8):
            if os.path.isdir(os.path.join(here, 'extracted', 'game-unpacked')) or \
                    os.path.isdir(os.path.join(here, 'cache', 'deca-work', 'gz')) or \
                    os.path.isdir(os.path.join(here, 'apps', 'gz-asset-studio')):
                return here
            parent = os.path.dirname(here)
            if parent == here:
                break
            here = parent
    return None


def clean_rel(rel):
    rel = rel.replace('\\', '/').strip('/')
    parts = [p for p in rel.split('/') if p not in ('', '.')]
    if not parts or any(p == '..' for p in parts):
        raise ValueError('Bad relative path: ' + rel)
    return '/'.join(parts)


def valid_mod_name(name):
    if not name or len(name) > 64:
        return False
    bad = '<>:"/\\|?*'
    return not any(c in bad for c in name) and name not in ('.', '..')


def _zip_rel_name(name):
    """Normalize a zip entry name to a safe VFS path, or None to skip it."""
    n = name.replace('\\', '/')
    while n.startswith('./'):
        n = n[2:]
    n = n.lstrip('/')
    if not n or n.endswith('/'):
        return None
    if n == '__MACOSX' or n.startswith('__MACOSX/'):
        return None
    parts = [p for p in n.split('/') if p not in ('', '.')]
    if not parts or any(p == '..' for p in parts) or ':' in parts[0]:
        return None
    if n.lower().endswith('.bak') or parts[-1] == '.DS_Store':
        return None
    return '/'.join(parts)


def read_zip_mod(zip_path):
    """Read a zip mod and return metadata and files.

    Layout A: mod.json at the zip root plus files/<VFS path> entries (same as
    a folder mod). Layout B: no mod.json; every entry is a VFS path, like a
    game gamedata folder (ai/... graphs/... textures/... editor/...).
    Returns dict(title, version, author, description, files, entries).
    entries maps VFS relative path -> zip entry name.
    """
    stem = os.path.splitext(os.path.basename(zip_path))[0]
    meta = {}
    entries = {}
    with zipfile.ZipFile(zip_path) as zf:
        names = {}
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = _zip_rel_name(info.filename)
            if rel:
                names[rel] = info.filename
        meta_entry = None
        for rel, entry in names.items():
            if rel.lower() == 'mod.json':
                meta_entry = entry
                break
        if meta_entry:
            try:
                meta = json.loads(zf.read(meta_entry).decode('utf-8', errors='replace'))
                if not isinstance(meta, dict):
                    meta = {}
            except Exception:
                meta = {}
            for rel, entry in names.items():
                if rel.lower().startswith(MOD_FILES + '/'):
                    sub = rel[len(MOD_FILES) + 1:]
                    if sub:
                        entries[sub] = entry
        else:
            entries = dict(names)
    return {
        'title': str(meta.get('title') or stem),
        'version': str(meta.get('version') or ''),
        'author': str(meta.get('author') or ''),
        'description': str(meta.get('description') or ''),
        'files': sorted(entries.keys()),
        'entries': entries,
    }


class ModStore:
    def __init__(self, moddev_root, game_root=None):
        self.moddev = os.path.abspath(moddev_root)
        self.game_root = os.path.abspath(game_root or os.path.dirname(self.moddev))
        self.mods_dir = os.path.join(self.moddev, 'mods')
        self.dropzone = os.path.join(self.game_root, 'dropzone')
        self.state_file = os.path.join(self.moddev, 'state', 'mods.json')
        self.legacy_deploy = os.path.join(self.moddev, 'state', 'deploy.json')
        self.legacy_ingame = os.path.join(self.moddev, 'state', 'ingame_mods.txt')
        self.backups_dir = os.path.join(self.moddev, 'backups')

    # ------------------------------------------------------------ state
    def _load_legacy_state(self):
        """Build a version 2 state from the old deploy.json and ingame_mods.txt."""
        mods = {}
        try:
            with open(self.legacy_deploy, 'r', encoding='utf-8') as f:
                old = json.load(f)
            for name, info in (old.get('mods') or {}).items():
                files = {}
                for rel, e in (info.get('files') or {}).items():
                    files[rel] = {
                        'hash': str(e.get('hash', '')),
                        'size': e.get('size'),
                        'backup': e.get('backup'),
                        'deployed_at': e.get('deployed_at', ''),
                    }
                mods[name] = {'enabled': True, 'files': files}
        except Exception:
            pass
        try:
            with open(self.legacy_ingame, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.read().splitlines()
        except Exception:
            lines = []
        for line in lines:
            if not line or line.startswith('#'):
                continue
            parts = line.split('\t')
            if len(parts) >= 2 and parts[0] == 'enabled':
                entry = mods.setdefault(parts[1], {'enabled': False, 'files': {}})
                entry['enabled'] = True
            elif len(parts) >= 5 and parts[0] == 'file':
                name, rel, h, backup = parts[1], parts[2], parts[3], parts[4]
                entry = mods.setdefault(name, {'enabled': False, 'files': {}})
                files = entry.setdefault('files', {})
                if rel not in files:
                    files[rel] = {
                        'hash': h,
                        'backup': None if backup == '-' else backup,
                    }
        return mods

    def load_state(self):
        if os.path.isfile(self.state_file):
            try:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    st = json.load(f)
                if isinstance(st, dict) and isinstance(st.get('mods'), dict):
                    st.setdefault('version', 2)
                    return st
            except Exception:
                pass
            return {'version': 2, 'mods': {}}
        mods = self._load_legacy_state()
        st = {'version': 2, 'mods': mods}
        if mods and (os.path.isfile(self.legacy_deploy) or os.path.isfile(self.legacy_ingame)):
            try:
                self.save_state(st)
            except Exception:
                pass
        return st

    def save_state(self, state):
        state['version'] = 2
        os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
        tmp = self.state_file + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, self.state_file)

    @staticmethod
    def _enabled(st, name):
        return bool((st.get('mods', {}).get(name) or {}).get('enabled', False))

    # ------------------------------------------------------------ mods
    def mod_path(self, name):
        if not valid_mod_name(name):
            raise ValueError('Bad mod name: ' + name)
        return os.path.join(self.mods_dir, name)

    def meta_path(self, name):
        return os.path.join(self.mod_path(name), MOD_META)

    def files_dir(self, name):
        return os.path.join(self.mod_path(name), MOD_FILES)

    def load_meta(self, name):
        with open(self.meta_path(name), 'r', encoding='utf-8') as f:
            return json.load(f)

    def save_meta(self, name, meta):
        os.makedirs(self.mod_path(name), exist_ok=True)
        with open(self.meta_path(name), 'w', encoding='utf-8') as f:
            json.dump(meta, f, indent=2)

    def zip_path(self, name):
        if not valid_mod_name(name):
            raise ValueError('Bad mod name: ' + name)
        return os.path.join(self.mods_dir, name + '.zip')

    def is_zip_mod(self, name):
        return os.path.isfile(self.zip_path(name)) and not os.path.isdir(self.mod_path(name))

    def list_mods(self):
        out = []
        if not os.path.isdir(self.mods_dir):
            return out
        st = self.load_state()
        items = []
        for entry in sorted(os.listdir(self.mods_dir), key=str.lower):
            full = os.path.join(self.mods_dir, entry)
            if os.path.isdir(full):
                items.append((entry, False, full))
            elif entry.lower().endswith('.zip') and os.path.isfile(full):
                items.append((os.path.splitext(entry)[0], True, full))
        seen = set()
        for name, is_zip, full in items:
            if not valid_mod_name(name) or name in seen:
                continue
            seen.add(name)
            if is_zip:
                try:
                    z = read_zip_mod(full)
                except Exception:
                    continue
                meta = {'title': z['title'], 'version': z['version'],
                        'author': z['author'], 'description': z['description']}
                files = z['files']
                size = os.path.getsize(full)
            else:
                try:
                    meta = self.load_meta(name)
                except Exception:
                    meta = {'name': name}
                files = []
                base = self.files_dir(name)
                if os.path.isdir(base):
                    for dp, dn, fn in os.walk(base):
                        for f in fn:
                            if f.endswith('.bak'):
                                continue
                            fullf = os.path.join(dp, f)
                            files.append(os.path.relpath(fullf, base).replace('\\', '/'))
                files.sort()
                base = self.files_dir(name)
                size = sum(os.path.getsize(os.path.join(base, r)) for r in files
                           if os.path.isfile(os.path.join(base, r)))
            mod_state = st['mods'].get(name) or {}
            entry = mod_state.get('files') or {}
            deployed = []
            missing = []
            modified = []
            for rel, info in entry.items():
                target = os.path.join(self.dropzone, rel.replace('/', os.sep))
                if not os.path.isfile(target):
                    missing.append(rel)
                elif sha256_file(target) != info.get('hash'):
                    modified.append(rel)
                else:
                    deployed.append(rel)
            out.append({
                'name': name,
                'title': meta.get('title', name),
                'version': meta.get('version', ''),
                'author': meta.get('author', ''),
                'description': meta.get('description', ''),
                'files': files,
                'zip': bool(is_zip),
                'builtin': '' if is_zip else str(meta.get('builtin', '')),
                'zip_path': full if is_zip else '',
                'deployed': deployed,
                'missing': missing,
                'modified': modified,
                'recorded': entry,
                'enabled': bool(mod_state.get('enabled', False)),
                'size': size,
            })
        return out

    def create_mod(self, name, title='', version='1.0', author='', description=''):
        if not valid_mod_name(name):
            raise ValueError('Invalid mod name. Use letters, digits, space, - or _.')
        p = self.mod_path(name)
        if os.path.isdir(p):
            raise FileExistsError('Mod already exists: ' + name)
        if os.path.isfile(self.zip_path(name)):
            raise FileExistsError('A zip mod with this name already exists: ' + name + '.zip')
        os.makedirs(os.path.join(p, MOD_FILES), exist_ok=True)
        self.save_meta(name, {'name': name, 'title': title or name, 'version': version,
                              'author': author, 'description': description,
                              'created': datetime.datetime.now().isoformat(timespec='seconds')})

    def add_file(self, name, src_path, rel_vpath):
        if self.is_zip_mod(name):
            raise RuntimeError('Zip mods are read-only. Unzip, edit, and zip again.')
        if not os.path.isdir(self.mod_path(name)):
            raise FileNotFoundError('No such mod: ' + name)
        rel = clean_rel(rel_vpath)
        src = os.path.abspath(src_path)
        if not os.path.isfile(src):
            raise FileNotFoundError('No such file: ' + src)
        if os.path.normcase(os.path.abspath(self.mod_path(name))) in os.path.normcase(src):
            raise ValueError('File is already inside this mod')
        dst = os.path.join(self.files_dir(name), rel.replace('/', os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isfile(dst) and sha256_file(dst) != sha256_file(src):
            # keep a copy of the old mod file
            shutil.copy2(dst, dst + '.bak')
        shutil.copy2(src, dst)
        return rel

    def remove_file(self, name, rel_vpath, force=False):
        if self.is_zip_mod(name):
            raise RuntimeError('Zip mods are read-only. Edit the zip file instead.')
        rel = clean_rel(rel_vpath)
        st = self.load_state()
        entry = st['mods'].get(name, {}).get('files', {})
        if rel in entry and not force:
            raise RuntimeError('File is deployed. Undeploy the mod first.')
        p = os.path.join(self.files_dir(name), rel.replace('/', os.sep))
        if os.path.isfile(p):
            os.remove(p)
        b = p + '.bak'
        if os.path.isfile(b):
            os.remove(b)
        return rel

    def delete_mod(self, name):
        st = self.load_state()
        if (st['mods'].get(name) or {}).get('files'):
            raise RuntimeError('Mod is deployed. Undeploy it before deleting.')
        if self.is_zip_mod(name):
            os.remove(self.zip_path(name))
            return
        p = self.mod_path(name)
        if os.path.isdir(p):
            shutil.rmtree(p)

    # ------------------------------------------------------------ deploy
    def deploy_mod(self, name):
        zip_info = None
        zpath = self.zip_path(name)
        if self.is_zip_mod(name):
            try:
                zip_info = read_zip_mod(zpath)
            except Exception as e:
                raise RuntimeError('Cannot read zip mod {}: {}'.format(name, e))
            files = list(zip_info['files'])
            base = None
        else:
            meta = self.load_meta(name)
            if meta.get('builtin'):
                raise RuntimeError('Built-in in-game feature ({}). Enable it in the in-game F8 menu '
                                   'or press its hotkey in game. It deploys no files.'.format(meta.get('builtin')))
            base = self.files_dir(name)
            if not os.path.isdir(base):
                raise FileNotFoundError('Mod has no files folder: ' + name)
            files = []
            for dp, dn, fn in os.walk(base):
                for f in fn:
                    if f.endswith('.bak'):
                        continue
                    full = os.path.join(dp, f)
                    files.append(os.path.relpath(full, base).replace('\\', '/'))
            files.sort()
        if not files:
            raise RuntimeError('Mod has no files to deploy')
        st = self.load_state()
        # conflict precheck: same file deployed by another mod
        conflicts = []
        for other, info in st['mods'].items():
            if other == name:
                continue
            for rel in (info.get('files') or {}):
                if rel in files:
                    conflicts.append('{} is deployed by mod {}'.format(rel, other))
        if conflicts:
            raise RuntimeError('File conflicts:\n' + '\n'.join(conflicts))
        os.makedirs(self.dropzone, exist_ok=True)
        stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        backup_root = os.path.join(self.backups_dir, '{}-{}'.format(stamp, name))
        mod_entry = st['mods'].setdefault(name, {})
        mod_entry['enabled'] = True
        entries = mod_entry.setdefault('files', {})
        log = []
        zf = zipfile.ZipFile(zpath) if zip_info is not None else None
        try:
            for rel in files:
                target = os.path.join(self.dropzone, rel.replace('/', os.sep))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                backup = None
                if os.path.isfile(target):
                    existing = entries.get(rel)
                    same = existing and existing.get('hash') == sha256_file(target)
                    if not same:
                        bpath = os.path.join(backup_root, rel.replace('/', os.sep))
                        os.makedirs(os.path.dirname(bpath), exist_ok=True)
                        shutil.copy2(target, bpath)
                        backup = os.path.relpath(bpath, self.moddev).replace('\\', '/')
                        log.append('backup  ' + rel)
                    else:
                        backup = existing.get('backup')
                if zf is not None:
                    with open(target, 'wb') as f:
                        f.write(zf.read(zip_info['entries'][rel]))
                else:
                    src = os.path.join(base, rel.replace('/', os.sep))
                    shutil.copy2(src, target)
                entries[rel] = {
                    'hash': sha256_file(target),
                    'size': os.path.getsize(target),
                    'backup': backup,
                    'deployed_at': datetime.datetime.now().isoformat(timespec='seconds'),
                }
                log.append('deploy  ' + rel)
                self.save_state(st)
        finally:
            if zf is not None:
                zf.close()
        return log

    def undeploy_mod(self, name, force=False):
        st = self.load_state()
        info = st['mods'].get(name)
        if not info or not info.get('files'):
            raise RuntimeError('Mod is not deployed: ' + name)
        entries = info['files']
        # modified-file check before any change
        problems = []
        for rel, e in entries.items():
            target = os.path.join(self.dropzone, rel.replace('/', os.sep))
            if os.path.isfile(target) and sha256_file(target) != e.get('hash'):
                problems.append(rel)
        if problems and not force:
            raise RuntimeError('These deployed files were changed after deploy:\n' + '\n'.join(problems) +
                               '\nUse force to restore or remove them anyway.')
        log = []
        for rel, e in list(entries.items()):
            target = os.path.join(self.dropzone, rel.replace('/', os.sep))
            backup = e.get('backup')
            bfull = os.path.join(self.moddev, backup.replace('/', os.sep)) if backup else None
            if bfull and os.path.isfile(bfull):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(bfull, target)
                log.append('restore ' + rel)
            else:
                if os.path.isfile(target):
                    os.remove(target)
                    log.append('remove  ' + rel)
                    # prune empty directories only (never unknown files)
                    d = os.path.dirname(target)
                    dz = os.path.abspath(self.dropzone)
                    while os.path.abspath(d).startswith(dz + os.sep):
                        try:
                            os.rmdir(d)
                        except OSError:
                            break
                        d = os.path.dirname(d)
            entries.pop(rel, None)
        info['files'] = {}
        info['enabled'] = False
        if not info.get('builtin'):
            st['mods'].pop(name, None)
        self.save_state(st)
        return log
