# The files a release puts out (as tabcat's tools/release.py). The extension and the server are released apart, each tagged with its own version:
#
#   extension-v<version>   (apps/extension/package.json)   extension-v<version>.zip         on GitHub: to install by hand (a bibcat/ folder,
#                                                                                           its ID fixed: mlphbmgdfddbjhepeemiecogbpngaohj)
#                                                          extension-v<version>-store.zip   to the Chrome Web Store only (its ID the store's)
#   server-v<version>      (apps/server/pyproject.toml)    bibcat_server-<version>-py3-none-any.whl
#                                                          the Docker image nda111/bibcat-server:<version> and :latest, for linux/amd64
#                                                          and linux/arm64 (`docker`; BIBCAT_IMAGE to name another; --push sends it to
#                                                          Docker Hub, signed in with `docker login`)
#
# The extension's releases are GitHub's "latest" (the README links there); the server's are published with "Set as the latest release"
# off. The server's update check finds its own by tag (apps/server/bibcat_server/updates.py). Each release's notes are
# docs/releases/<tag>.md. Pushing the tag runs this on GitHub (.github/workflows/release.yml); by hand, it builds into releases/ (not
# kept in git), from the files as they are.
#
# Usage: python tools/release.py [extension|server|docker] [--out DIR] [--push]   (the extension: npm and the packages installed: npm ci)
import argparse, json, os, pathlib, re, shutil, subprocess, sys, tempfile, tomllib, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT = ROOT / 'apps/extension'
SERVER = ROOT / 'apps/server'


def write_zip(path: pathlib.Path, folder: pathlib.Path, prefix=''):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p for p in folder.rglob('*') if p.is_file()):
            z.write(f, prefix + f.relative_to(folder).as_posix())


def extension(out: pathlib.Path) -> list:
    npm = shutil.which('npm') or sys.exit('no npm (export PATH=$PWD/.venv/bin:$PATH)')
    version = json.loads((EXT / 'package.json').read_text())['version']
    made = []
    # (the store's (production: no key, its ID the store's), and one to install by hand (--mode hand: the fixed key); neither lets localhost in)
    for mode, folder, name, prefix in (('production', 'chrome-mv3', f'extension-v{version}-store.zip', ''), ('hand', 'chrome-mv3-hand', f'extension-v{version}.zip', 'bibcat/')):
        shutil.rmtree(EXT / '.output' / folder, ignore_errors=True)
        subprocess.run([npm, 'exec', '-w', '@bibcat/extension', '--', 'wxt', 'build', '--mode', mode], cwd=ROOT, check=True)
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


def server_version() -> str:
    version = tomllib.load(open(SERVER / 'pyproject.toml', 'rb'))['project']['version']
    init = re.search(r"__version__ = '([^']+)'", (SERVER / 'bibcat_server/__init__.py').read_text())[1]
    if init != version:
        sys.exit(f'apps/server/bibcat_server/__init__.py says {init}, pyproject.toml {version}')
    return version


def server(out: pathlib.Path) -> list:
    """The wheel, built from a copy of apps/server (none of what's lying about in it: only what git keeps)"""
    server_version()
    src, build = pathlib.Path(tempfile.mkdtemp(prefix='bibcat-server-')), tempfile.mkdtemp(prefix='bibcat-build-')
    for path in subprocess.run(['git', 'ls-files', '-z', '--', 'apps/server'], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split('\0'):
        if path and (ROOT / path).is_file():
            (src / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / path, src / path)
    # (pip, as on GitHub; or uv, whose environments have none)
    has_pip = subprocess.run([sys.executable, '-m', 'pip', '--version'], capture_output=True).returncode == 0
    uv = shutil.which('uv')
    if has_pip or not uv:
        subprocess.run([sys.executable, '-m', 'pip', 'wheel', '--no-deps', '--quiet', '--disable-pip-version-check', '-w', build, src / 'apps/server'], check=True)
    else:
        subprocess.run([uv, 'build', '--wheel', '--quiet', '--out-dir', build, src / 'apps/server'], check=True)
    made = [pathlib.Path(shutil.copy(pathlib.Path(build) / name, out / name)) for name in os.listdir(build) if name.endswith('.whl')]
    shutil.rmtree(src, True); shutil.rmtree(build, True)
    return made


IMAGE = os.environ.get('BIBCAT_IMAGE', 'nda111/bibcat-server')
PLATFORMS = 'linux/amd64,linux/arm64'


def docker(out=None, push=False) -> list:
    """The server's image for both platforms, tagged with its version and latest. Pushed (--push), or else built for both (to know they
    build) and the one for this computer loaded here, to run."""
    version, cli = server_version(), shutil.which('docker') or sys.exit('no Docker to build with')
    tags = [f'{IMAGE}:{version}', f'{IMAGE}:latest']
    base = [cli, 'buildx', 'build', '--build-arg', f'VERSION={version}', *sum((['-t', t] for t in tags), [])]
    if push:
        subprocess.run([*base, '--platform', PLATFORMS, '--push', 'apps/server'], cwd=ROOT, check=True)
    else:
        subprocess.run([*base, '--platform', PLATFORMS, 'apps/server'], cwd=ROOT, check=True)
        subprocess.run([*base, '--load', 'apps/server'], cwd=ROOT, check=True)
    return tags


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description="Build a release's files.")
    ap.add_argument('part', nargs='?', choices=['extension', 'server', 'docker'], help='one part only (default: the extension and the server)')
    ap.add_argument('--out', default=str(ROOT / 'releases'))
    ap.add_argument('--push', action='store_true', help='docker: push the image to its registry')
    a = ap.parse_args()
    out = pathlib.Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for part in [a.part] if a.part else ['extension', 'server']:
        for path in {'extension': extension, 'server': server, 'docker': lambda o: docker(o, a.push)}[part](out):
            print(path)
