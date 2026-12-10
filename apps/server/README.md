# bibcat server

Your own bibcat server, for your own computers: it hosts bibcat at your address, with accounts (each with its own
library) and an admin page. bibcat works without one, keeping the library in the browser; this is for when you want
the same library in several browsers, or for several people each with their own.

Signed in to the same account in several browsers, each has the same library: the references, collections, tags,
notes and the PDFs attached. The settings (the language, the citation style) stay with each browser. Changes made
offline wait in the browser and go once the server can be reached; none are lost. A browser signed in for the first
time to an account with nothing in it yet brings its library along; to an account that has one, it takes that one.

### How sync works

Each browser sends its changes (a reference or a collection, put whole, or taken away), each with an id of its own,
and the server numbers them in the order they come (a change sent twice is kept once). Every browser takes the changes
in that order and applies them the same way, so all end up the same; two changes to the same reference at once: the
later one wins. Now and then a browser sends a whole copy, and older changes are let go (the last 5000 stay, for
browsers a little behind). The server doesn't read any of it. The API, under `/api/sync/` (signed in; the header
`X-Bibcat-Account` names the account the browser means, and another one signed in is refused):

| | |
|---|---|
| `GET state` | the latest whole copy and the changes after it |
| `GET ops?after=N` | the changes after number N (`more`: there are more; `reload`: too far behind, start from `state`) |
| `POST ops` | `{device, ops: [{id, body}]}`: changes, in order; answers the number each got |
| `PUT snapshot` | `{seq, body}`: a whole copy as of change `seq` (`first`: the account's first, only while there's nothing) |
| `GET /api/live` | server-sent events: `head` (the latest change's number) at once whenever it moves on |

The PDFs are kept apart from the database, in the data folder (`files/<account>/`), each under its SHA-256:

| | |
|---|---|
| `GET /api/files` | the account's files: their hashes and sizes |
| `PUT /api/files/<sha256>` | a file, kept if it is what it's named for (512 MB at most) |
| `GET /api/files/<sha256>` | the file |
| `DELETE /api/files/<sha256>` | gone |

A change shows in the account's other browsers within a second or so while bibcat is open there. Sync bodies up to
32 MB, gzipped or not; answers are gzipped when it's worth it.

## Install

It's released tagged `server-v<version>` on [GitHub Releases](https://github.com/nda111/bibcat/releases?q=server-v);
what changed is in [CHANGELOG.md](CHANGELOG.md).

**With pip** (Python 3.10 or newer), in a virtual environment of its own:

```sh
python3 -m venv ~/bibcat-server && cd ~/bibcat-server
bin/pip install https://github.com/nda111/bibcat/releases/download/server-v0.1.0/bibcat_server-0.1.0-py3-none-any.whl
bin/bibcat-server --port 8090
```

(On Windows: `Scripts\pip` and `Scripts\bibcat-server`.) From a checkout of the repository, `pip install ./apps/server`.

**With Docker**: the image [`nda111/bibcat-server`](https://hub.docker.com/r/nda111/bibcat-server), for amd64 and
arm64:

```sh
docker run -d --name bibcat --restart unless-stopped \
  -p 127.0.0.1:8090:8090 -v bibcat-data:/data nda111/bibcat-server:latest
```

[DOCKER.md](DOCKER.md) has the rest: keeping the data (or the database alone) in a folder of your own, Compose, tags,
settings, updating, backing up and restoring.

### First visit

Open it in a browser **on the server's own computer** (<http://localhost:8090>): the first visit makes the first
account, an admin. (Only this computer may, unless `--setup-from` says otherwise: anyone else reaching a new server
would make themselves its admin.) Then open the server's address in each browser and sign in: that's all. Invite
others from the admin page (`/admin`), or open sign-up there.

The web app it serves is bibcat's own, as at bibcat.ghyeok.com: fetched from GitHub the first time and updated from
the admin page (`--dashboard auto`, the default), or from a folder of your own (`--dashboard path/to/apps/web/dist`).

## HTTPS

Passwords and everyone's data travel to the server, so when other computers reach it, put it behind HTTPS. Keep
bibcat-server listening on this computer only (`--host 127.0.0.1`, the default) and let a reverse proxy take the
outside connections:

**Caddy** gets and renews a certificate by itself:

```
bibcat.example.com {
    reverse_proxy 127.0.0.1:8090
}
```

**nginx** (with a certificate from Let's Encrypt's certbot, or your own):

```nginx
server {
    listen 443 ssl;
    server_name bibcat.example.com;
    ssl_certificate     /etc/letsencrypt/live/bibcat.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/bibcat.example.com/privkey.pem;
    client_max_body_size 10m;                      # (the largest sync body is 8 MB)

    location / {
        proxy_pass http://127.0.0.1:8090;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 1h;                     # (live updates are long-lived streams: /api/live, /api/sync/events)
    }
}
```

- The proxy must set `X-Forwarded-For`: bibcat-server reads each visitor's address from it (for sign-in waits,
  the security record, and who may set it up or use the admin page). It believes it only from
  `--trusted-proxies` (this computer by default); a proxy on another computer goes in that list.
- Live updates are server-sent events; the server already tells nginx not to buffer them (`X-Accel-Buffering: no`).
  Other proxies may need buffering turned off for `/api/live` and `/api/sync/events`.
- **Tailscale:** on a tailnet with HTTPS on, the admin page serves the server at its `https://<machine>.<tailnet>.ts.net`
  address in one switch (`tailscale serve`), with no certificate or proxy to set up.

## Working on it

From the top of a bibcat checkout, `uv sync` puts the server in `.venv`, installed in place (edits to `apps/server/`
apply on the next start). Build the web app, then run the server with it and its data in `data/` (kept out of git):

```sh
uv sync && export PATH=$PWD/.venv/bin:$PATH && npm install && npm run build
bibcat-server --dashboard apps/web/dist --data-dir data --port 8090
```

and open <http://localhost:8090>. For the web app's own dev server with the API beside it, run the server as above
and `npm run dev`: it passes `/api` on to port 8090 (see apps/web/vite.config.ts). Tests: `python apps/server/tests/test_api.py`,
and the browser's, with the server, in `tests/` (`python tests/run.py`).

## Keep it running

bibcat-server is one process with one database file, so it needs no workers or launcher of its own: what
keeps it up is whatever starts services on your machine. Pick one:

- **Docker** (any OS): `docker compose up -d` in this folder (see `compose.yaml`). It starts again after
  a crash or a reboot.
- **Linux, systemd**: a unit such as

  ```ini
  # /etc/systemd/system/bibcat-server.service
  [Unit]
  Description=bibcat server
  After=network-online.target

  [Service]
  ExecStart=/opt/bibcat/.venv/bin/bibcat-server --data-dir /var/lib/bibcat-server
  Restart=on-failure
  User=bibcat

  [Install]
  WantedBy=multi-user.target
  ```

  then `sudo systemctl enable --now bibcat-server`.
- **Windows**: Task Scheduler, starting it as you sign in, with no window, and again within a minute if it stops.
  In PowerShell (with bibcat-server installed in `C:\bibcat-server` and its data in `C:\bibcat-server-data`):

  ```powershell
  $action = New-ScheduledTaskAction -Execute 'conhost.exe' -WorkingDirectory 'C:\bibcat-server-data' `
    -Argument '--headless C:\bibcat-server\Scripts\python.exe -m bibcat_server --data-dir C:\bibcat-server-data --port 8090'
  $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
  Register-ScheduledTask -TaskName 'bibcat server' -Action $action -Trigger $trigger -Settings $settings
  Start-ScheduledTask -TaskName 'bibcat server'
  ```

  It keeps running while the computer is locked. To have it start before anyone signs in, make the trigger
  `-AtStartup` and run it as another account (that needs an administrator's PowerShell).

While working on the server, `--reload` starts it again whenever its code changes.

## Settings

Set before it starts, on the command line, in the environment, or in `config.toml` in the data folder:

| Setting | Command line | Environment | Default |
|---|---|---|---|
| Data folder (the database, the PDFs, the web app's files) | `--data-dir` | `BIBCAT_DATA` | `~/.local/share/bibcat-server` (Windows: `%LOCALAPPDATA%\bibcat-server`) |
| Address to listen on | `--host` | `BIBCAT_HOST` | `127.0.0.1` |
| Port | `--port` | `BIBCAT_PORT` | `8090` |
| Dashboard | `--dashboard` | `BIBCAT_DASHBOARD` | `auto`: the latest from GitHub, as bibcat.ghyeok.com; or a folder with its files (apps/web/dist) |
| Who may make the first account (the admin) | `--setup-from` | `BIBCAT_SETUP_FROM` | this computer only (`127.0.0.1/32,::1/128`) |
| Who may use the admin page | `--admin-from` | `BIBCAT_ADMIN_FROM` | anywhere (`0.0.0.0/0,::/0`) |
| Who it says it's a bibcat server to (finding it: `/api/hello`, the tailnet's list) | `--hello-from` | `BIBCAT_HELLO_FROM` | anyone (`0.0.0.0/0,::/0`); empty: no one |
| Proxies whose `X-Forwarded-For` is believed | `--trusted-proxies` | `BIBCAT_TRUSTED_PROXIES` | this computer only |
| Where it's seen from outside (behind a proxy), told to the CSW Studio family's apps (below) | `--public-url` | `BIBCAT_PUBLIC_URL` | where Tailscale's serve has it, if it does; else not said |

The lists take addresses or networks, comma-separated (`192.168.0.0/16,10.1.2.3`). Behind a proxy on another
computer, add it to the trusted proxies, or every visitor looks like the proxy.

The admin page also keeps a security record: sign-ins and failed attempts (when, from which address, which browser),
changes to accounts and what admins did, kept 90 days unless set otherwise; each account sees its own on its account
page. What anyone keeps in bibcat is never in it.

Everything else (accounts, sign-up and invitations, how long sign-ins last and how many wrong passwords before a wait, signing everyone out, updating the dashboard, backups) is on the admin page, at `/admin`.

## Finding it on the network

The server says what it is to pages looking for bibcat servers on the network, as tabcat's does for tabcat's explore
page (bibcat's own page for it isn't made yet):

- A server can be found only if it listens on the network (`--host 0.0.0.0`); one on 127.0.0.1 is for its own computer.
- It says itself as `bibcat.local` on the network (mDNS), unless it listens on 127.0.0.1 only, or `BIBCAT_NO_MDNS` is
  set. In Docker (bridge network) that doesn't reach the network.
- Each server answers `/api/hello` to any page: that it's bibcat, its computer's name and its version, nothing else;
  and `/api/explore/tailnet` lists the tailnet's bibcat servers (Tailscale on its computer says which computers there
  are; each is asked at its HTTPS address and at ports 8090 and 8080). To keep both to some networks, a campus's
  say, set `hello_from = "163.160.0.0/16, 163.180.0.0/16"`; asked from elsewhere, there's no such thing (404).

### The CSW Studio family's apps on this computer

As it starts, the server writes itself into `~/.csw-studio/apps/bibcat-<port>.json` (its name, version, port, and where
it's seen from outside: see `--public-url`), and takes itself out as it stops; tabcat's and pdfcat's servers do the same.
Any of them says what's there at `/.well-known/csw-studio.json` (those running only, nothing of anyone's), so that an
extension of the family linked with one server finds the others on the same computer (its settings, **Find**). It's
open to whoever `hello_from` lets find the server.

## Back it up and restore

Everything the server keeps is one SQLite file, `bibcat.db` in the data folder (or where the admin page moved it:
`database` in `config.toml`).

**Automatic backups**: every 24 hours (from starting, checked hourly), into `backups/` beside the
database, the last 14 kept; both are set on the admin page (0 hours: none). Under **Backups** there, each can be
downloaded, deleted, or **restored** while the server runs: a backup of how it is is made first (kept until you delete
it, as are the ones you make with **Back up now**), and every browser takes the restored data as it next syncs.
Each is gzipped (`bibcat-<date>-<time>-<kind>.db.gz`: `gunzip` it for the SQLite file). An automatic backup with
nothing new since the newest one (sign-ins aside) isn't made; the admin page says so on
that newest one (**No change since · checked** when), so a backup skipped is told from one missed.
A restore puts back everything, accounts and sign-ins too. Keep a copy somewhere else as well: `backups/` is on the
same disk.

To back it up by hand:

- **Download a copy** from the admin page (a consistent copy, made while it runs), or
- **copy the file** while the server is stopped, with its `bibcat.db-wal` and `bibcat.db-shm` if they're there.

To restore: stop the server, put the copy in place as `bibcat.db`, delete any `bibcat.db-wal` and `bibcat.db-shm`
beside it, and start the server. A copy from an older version is brought up to date as it starts (see below).

With Docker, the file must belong to the server's user (uid 10001), or it can't write to it. With the copy in the
current folder as `bibcat-backup.db`, and the container stopped:

```sh
docker run --rm -v bibcat-data:/data -v "$PWD":/backup alpine sh -c \
  'cp /backup/bibcat-backup.db /data/bibcat.db && rm -f /data/bibcat.db-wal /data/bibcat.db-shm && chown -R 10001:10001 /data'
```

then start the container again.

To keep it elsewhere (another disk, a synced folder), move it on the admin page, from the server's own computer;
the new place is kept in `config.toml` as `database`.

## Upgrade

The admin page says when a newer server release is out.

- **pip:** installed with pip and opened on the server's own computer, the admin page installs it and starts the
  server again in one click. Or by hand: `pip install --upgrade <the new release's .whl address>`, then start it again.
- **Docker:** `docker compose pull && docker compose up -d` (or `docker pull nda111/bibcat-server:latest`, then
  remove the container and run it again with the same volume). Built from a checkout: `git pull`, then
  `docker compose up -d --build`. The data stays in its volume.
- **A checkout** (`pip install -e`): `git pull` and start it again.

The dashboard updates by itself once a day (turn that off on the admin page; then **Update now** there).

On its first start after an upgrade, the server brings its database up to date if the new version changed its
shape. It first keeps a copy beside it, `bibcat.db.v<n>.bak` (`n`, the database version it came from), then makes
each change in a transaction of its own (bibcat_server/db.py has the versions). A database from a
newer server than the one starting isn't opened: the server says so and stops. To go back to an older server, restore
the `.bak` copy made before upgrading (changes since then are lost).

## Known limits

- There's no storage limit per account: anyone with an account can keep as much as they like (each sync body is at
  most 32 MB, each PDF 512 MB).
- Behind a reverse proxy, the proxy must send `X-Forwarded-For` and be in `--trusted-proxies` (see [HTTPS](#https)).
  Addresses in that list are taken for proxies, so a visitor coming from one of them (with Docker: from the server's
  own computer, through Docker's network) could give the server another address of their own choosing.
- One server process with one database file: run one copy of it per data folder.
- It began as [tabcat's server](https://github.com/nda111/tabcat/tree/main/server): some of tabcat's API is still there
  (shared workspaces and their mail), unused by bibcat for now.

## Security record codes

The admin page's security record, and its CSV export, give each entry a code that's the same in every language
(the CSV's *Event code* and *Detail code* columns). Entries are kept as many days as the admin page says (90 by default).

| Code | What happened | Detail code |
|---|---|---|
| `setup` | The server was set up: its first account, an admin | |
| `signup` | An account was made by signing up | `invite`: with an invitation |
| `login_ok` | Signed in | `2fa`: with two-step sign-in |
| `login_fail` | A wrong password (the *Username tried* column says which username) | `unknown`: no account has that username |
| `login_locked` | Too many wrong tries from that address: held off | |
| `login_refused` | A sign-in to a suspended account | `suspended` |
| `twofa_fail` | A wrong two-step sign-in code | |
| `recovery_used` | Signed in with a recovery code | `left:N`: N codes left |
| `password_wrong` | A wrong current password (changing it, turning 2FA off, new recovery codes) | |
| `rate_limited` | That address sent more than 240 API calls in a minute: held off (at most one entry a minute) | `n:N`: N calls turned away since the last entry |
| `logout` | Signed out | |
| `password_changed` | Changed their password | |
| `account_deleted` | Deleted their own account | |
| `twofa_on` / `twofa_off` | Turned two-step sign-in on / off | |
| `recovery_new` | Made new recovery codes | |
| `session_ended` | Signed out of another device from their account page | the device's address and browser |
| `logout_others` | Signed out of all their other devices | |
| `user_added` | An admin added the account (the *By admin* column says who) | `admin`: as an admin |
| `role_changed` | An admin changed the account's role | `admin` / `user`: what it became |
| `suspended` / `unsuspended` | An admin suspended / unsuspended the account | |
| `password_reset` | An admin reset the account's password | |
| `twofa_reset` | An admin turned the account's two-step sign-in off | |
| `user_deleted` | An admin deleted the account | |
| `settings_changed` | An admin changed the server's settings | the settings and their new values |
| `logout_all` | An admin signed everyone else out | |
| `invite_created` / `invite_deleted` | An admin made / deleted an invitation | `days:N`: it lasts N days |
| `db_moved` | An admin moved the database | its new place |
| `server_updated` | An admin updated the server | the version |
| `tailscale_serve` | An admin turned serving at the Tailscale HTTPS address on or off | `on` / `off` |

What anyone keeps in bibcat (links, groups, notes) is never in the record.

## Locked out, or starting over

- **Someone forgot their password:** an admin presses **Reset password** on their row of the admin page and
  passes the new password on. They can change it on their account page.
- **The admin forgot theirs,** or every admin is locked out: on the server's computer, run
  `bibcat-server reset-password USERNAME` (it asks for the new one, and turns the account back on).
  `bibcat-server make-admin USERNAME` makes an account an admin again.
- **Two-step sign-in (2FA) locked out** (the phone and the recovery codes gone): an admin turns it off from the
  admin page (the 2FA mark by the name), or, on the server's computer, `bibcat-server reset-2fa USERNAME`.
- **Start over:** stop the server and run `bibcat-server reset-server`. Every account, invitation and setting
  goes (the dashboard and `config.toml` stay); the next visit makes the first account again.

With Docker, run these in the container: `docker compose exec bibcat bibcat-server reset-password USERNAME`;
to start over, `docker compose stop`, then `docker compose run --rm bibcat bibcat-server reset-server`.
Add `--data-dir` if the server was started with one.
