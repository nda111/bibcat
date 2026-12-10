# The files a release puts out (as tabcat's tools/release.py). The extension and the server are released apart, each tagged with its own version:
#
#   extension-v<version>   (apps/extension/package.json)   extension-v<version>.zip         on GitHub: to install by hand (a bibcat/ folder,
#                                                                                           its ID fixed: mlphbmgdfddbjhepeemiecogbpngaohj)
#                                                          extension-v<version>-store.zip   to the Chrome Web Store only (its ID the store's)
#   server-v<version>      (apps/server/pyproject.toml)    (not yet: the server's update check looks for these tags: updates.py)
#
# The extension's releases are GitHub's "latest" (the README links there). Each release's notes are docs/releases/<tag>.md. Pushing the
# tag runs this on GitHub (.github/workflows/release.yml); by hand, it builds into releases/ (not kept in git), from the files as they are.
#
# Usage: python tools/release.py [extension] [--out DIR]   (npm and the packages installed: npm ci)
import argparse, json, os, pathlib, shutil, subprocess, sys, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT = ROOT / 'apps/extension'
NPM = shutil.which('npm') or sys.exit('no npm (export PATH=$PWD/.venv/bin:$PATH)')


def write_zip(path: pathlib.Path, folder: pathlib.Path, prefix=''):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p for p in folder.rglob('*') if p.is_file()):
            z.write(f, prefix + f.relative_to(folder).as_posix())


def extension(out: pathlib.Path) -> list:
    version = json.loads((EXT / 'package.json').read_text())['version']
    made = []
    # (the store's (production: no key, its ID the store's), and one to install by hand (--mode hand: the fixed key); neither lets localhost in)
    for mode, folder, name, prefix in (('production', 'chrome-mv3', f'extension-v{version}-store.zip', ''), ('hand', 'chrome-mv3-hand', f'extension-v{version}.zip', 'bibcat/')):
        shutil.rmtree(EXT / '.output' / folder, ignore_errors=True)
        subprocess.run([NPM, 'exec', '-w', '@bibcat/extension', '--', 'wxt', 'build', '--mode', mode], cwd=ROOT, check=True)
        built = EXT / '.output' / folder
        manifest = json.loads((built / 'manifest.json').read_text())
        hello = json.loads((built / 'hello.json').read_text())
        # (what's put out checked: its version the package's, the key only where it's meant to be, no page on this computer let in)
        assert manifest['version'] == version == hello['version'], (manifest['version'], version, hello)
        assert ('key' in manifest) == (mode == 'hand'), mode
        allowed = json.dumps([manifest.get('host_permissions'), manifest.get('externally_connectable'), manifest.get('content_scripts')])
        assert 'localhost' not in allowed and '127.0.0.1' not in allowed and 'mine.example' not in allowed, allowed
        made.append(out / name)
        write_zip(out / name, built, prefix)  # (by hand: a bibcat/ folder, which, unzipped, is the folder to load)
    return made


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description="Build a release's files.")
    ap.add_argument('part', nargs='?', choices=['extension'], default='extension')
    ap.add_argument('--out', default=str(ROOT / 'releases'))
    a = ap.parse_args()
    out = pathlib.Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for path in {'extension': extension}[a.part](out):
        print(path)
