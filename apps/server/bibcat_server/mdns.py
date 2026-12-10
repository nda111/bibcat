"""Saying on the local network that a bibcat server is here, for the dashboard's explore page (bibcat.ghyeok.com/explore)
to find it: bibcat.local (mDNS, as printers and the like say themselves), and the service _bibcat._tcp. Only for a server
listening beyond this computer (host 0.0.0.0, or a LAN address of its own): one on 127.0.0.1 is no one else's to find.
With BIBCAT_NO_MDNS (tests), or zeroconf missing, nothing. Two servers on one network both answer to bibcat.local: the
explore page finds the others by looking through the network's addresses too."""
import ipaddress
import os
import socket

HOSTNAME = 'bibcat.local.'


def lan_addresses(host: str) -> list[str]:
    """This computer's own IPv4 addresses on a private network (the one it listens on, if it's one)."""
    if host not in ('0.0.0.0', '::', ''):
        return [host] if _private(host) else []
    found = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    try:  # (the address a packet out would leave from: nothing is sent)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('10.255.255.255', 1))
            found.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(a for a in found if _private(a))


def _private(a: str) -> bool:
    try:
        ip = ipaddress.ip_address(a)
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback and not ip.is_link_local and ip not in ipaddress.ip_network('100.64.0.0/10')


def announce(host: str, port: int):
    """Says it; returns what stops it again (None: nothing said)."""
    if os.environ.get('BIBCAT_NO_MDNS'):
        return None
    addresses = lan_addresses(host)
    if not addresses:
        return None
    try:
        from zeroconf import IPVersion, ServiceInfo, Zeroconf
    except ImportError:
        return None
    try:
        zc = Zeroconf(ip_version=IPVersion.V4Only)
        info = ServiceInfo('_bibcat._tcp.local.', f'bibcat on {socket.gethostname()[:40]}._bibcat._tcp.local.',
                           addresses=[socket.inet_aton(a) for a in addresses], port=port, server=HOSTNAME,
                           properties={'path': '/'})
        zc.register_service(info, allow_name_change=True)
    except Exception as e:  # (no network, a port taken: the server runs all the same)
        print(f'bibcat-server: could not say itself on the network (mDNS): {e}')
        return None

    def stop():
        try:
            zc.unregister_service(info)
            zc.close()
        except Exception:
            pass
    return stop
