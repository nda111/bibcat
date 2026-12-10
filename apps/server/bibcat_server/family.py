"""The CSW Studio family's apps on this computer (bibcat, tabcat, …): each server writes itself into ~/.csw-studio/apps/ as it
starts (<app>-<port>.json) and takes itself out as it stops; any of them says what's there, at /.well-known/csw-studio.json, so that
an extension linked with one of them finds the rest (see .claude/tasks/12_family_find.md). Nothing of anyone's: names, versions,
addresses. (CSW_STUDIO_HOME moves the folder: for the tests.)"""
import json
import os
import tempfile
from pathlib import Path

from . import __version__


def folder() -> Path:
    return Path(os.environ.get('CSW_STUDIO_HOME') or Path.home() / '.csw-studio') / 'apps'


def alive(pid) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == 'nt':  # (os.kill there would end it: asked of the system instead)
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # (PROCESS_QUERY_LIMITED_INFORMATION)
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # (STILL_ACTIVE)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # (another user's: there)
        return True
    return True


def outside(port: int, public_url: str = '') -> str:
    """Where it's seen from outside: as set (a proxy's), else where Tailscale's serve has it (https://<name>[:<port>]), else not known."""
    if public_url:
        return public_url.rstrip('/')
    from . import tailscale
    try:
        me = tailscale.status(port)
    except Exception:
        return ''
    return (me.get('url') or '') if me.get('serving') else ''


def register(port: int, address: str = '', scheme: str = 'http'):
    """Written in (atomically: to a file beside it, then renamed), and a function that takes it out again; None if it couldn't be."""
    try:
        where = folder()
        where.mkdir(parents=True, exist_ok=True)
        os.chmod(where.parent, 0o700)
        os.chmod(where, 0o700)
        me = {'app': 'bibcat', 'version': __version__, 'port': port, 'scheme': scheme, **({'address': address.rstrip('/')} if address else {}), 'pid': os.getpid()}
        path = where / f'bibcat-{port}.json'
        fd, tmp = tempfile.mkstemp(dir=where, prefix='.bibcat-', suffix='.tmp')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(me, f)
        os.replace(tmp, path)
    except OSError:
        return None

    def gone():
        try:  # (only if it's still this one's: another started on the port since keeps it)
            if json.loads(path.read_text(encoding='utf-8')).get('pid') == os.getpid():
                path.unlink()
        except (OSError, ValueError):
            pass
    return gone


def apps() -> list:
    """What's there now, those whose server is running (the rest, left by one that stopped without saying, taken out), without their pids."""
    out = []
    try:
        files = sorted(folder().glob('*.json'))
    except OSError:
        return out
    for f in files:
        try:
            one = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(one, dict) or not isinstance(one.get('app'), str):
            continue
        if not alive(one.get('pid')):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass
            continue
        said = {'app': one['app'], 'version': str(one.get('version', ''))}
        if isinstance(one.get('address'), str) and one['address']:
            said['address'] = one['address']
        if isinstance(one.get('port'), int):
            said['port'] = one['port']
        if one.get('scheme') in ('http', 'https'):
            said['scheme'] = one['scheme']
        out.append(said)
    return out
