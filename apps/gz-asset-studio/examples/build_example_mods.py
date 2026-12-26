"""Rebuild the example mods into ModDev/mods from the unpacked game files.

Run from anywhere:
  cache/venv-deca/Scripts/python.exe apps/gz-asset-studio/examples/build_example_mods.py

The same builder is used by the "Add Example Mods" button in the Mod Manager.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
if APP not in sys.path:
    sys.path.insert(0, os.path.dirname(APP))

import gz_asset_studio as G  # noqa: E402
import gz_backends as B  # noqa: E402
import gz_examples as EX  # noqa: E402
import gz_mods as M  # noqa: E402


def main():
    appd = G.app_dir()
    root = G.default_root()
    if not root or not os.path.isdir(root):
        print('Unpacked game folder not found.')
        return 1
    work = B.find_deca_work(root, appd)
    moddev = M.find_moddev_root(root, appd)
    if not work or not moddev:
        print('DECA database or ModDev folder not found.')
        return 1
    game = os.path.dirname(moddev)
    deca = B.DecaText(G.resource_dir(), work)
    store = M.ModStore(moddev, game)
    res = EX.build_example_mods(deca, store, log=print)
    print('')
    for name, nfiles, nops in res:
        print('{}: {} file(s), {} value edit(s)'.format(name, nfiles, nops))
    print('Mods folder:', store.mods_dir)
    print('Enable a mod in the Mod Manager window (or Deploy Mod in the app) to use it in the game.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
