The first release of bibcat server: [bibcat](https://bibcat.ghyeok.com/) at an address of your own, behind sign-in, with each account's library and its PDFs in step across browsers.

## Install

With Python 3.10 or later, in a virtual environment of its own:

```
python3 -m venv ~/bibcat-server && cd ~/bibcat-server
bin/pip install https://github.com/nda111/bibcat/releases/download/server-v0.1.0/bibcat_server-0.1.0-py3-none-any.whl
bin/bibcat-server --port 8090
```

Or with Docker (amd64 and arm64):

```
docker run -d --name bibcat --restart unless-stopped \
  -p 127.0.0.1:8090:8090 -v bibcat-data:/data nda111/bibcat-server:latest
```

Then open <http://localhost:8090> on the same computer to make the first account (the admin), and sign in from each browser. HTTPS, Tailscale and running it as a service: see the [server guide](https://github.com/nda111/bibcat/tree/main/apps/server#readme).

## What it does

- **Sync**: the references, collections, tags, notes and attached PDFs of each account are the same in every browser signed in to it, within a second or so. Changes made offline wait in the browser and go once the server is back.
- **Accounts**: the first visit makes the admin. Sign-up closed, by invitation or open. Several accounts in one browser to switch between.
- **Security**: two-step sign-in with recovery codes, the devices you're signed in on, waits after wrong passwords, and a security record of sign-ins and account changes.
- **Admin page**: users, security settings, backups (made on a schedule and by hand, put back in a click), the database file's place, Tailscale HTTPS, and updates of the dashboard and the server.
- **The CSW Studio family**: the server lists the family's apps running on its computer at `/.well-known/csw-studio.json`, so the extensions of bibcat, pdfcat and tabcat can find them.

It began as tabcat's server; what changed is in the [changelog](https://github.com/nda111/bibcat/blob/main/apps/server/CHANGELOG.md).
