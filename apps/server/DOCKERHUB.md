<!-- The Docker Hub repository's overview (hub.docker.com/r/nda111/bibcat-server): paste it there with each release.
     Short description (100 characters at most):
     Your own bibcat server: your reference library and its PDFs in step across browsers, with accounts. -->

# bibcat server

Your own server for [bibcat](https://github.com/nda111/bibcat), the reference manager that runs in the browser: bibcat
at an address of your own, behind sign-in. Each account's library (references, collections, tags, notes and the PDFs
attached) stays the same in every browser signed in to it, live; an admin page runs it all.

## Run it

```sh
docker run -d --name bibcat --restart unless-stopped \
  -p 127.0.0.1:8090:8090 -v bibcat-data:/data nda111/bibcat-server:latest
```

Then open <http://localhost:8090> **on the same computer** to make the first account (the admin), and in each
browser choose **Connect to a server…** from bibcat's toolbar menu. Put it behind HTTPS (Caddy, nginx, Tailscale)
before other computers reach it: see the [server guide](https://github.com/nda111/bibcat/tree/main/apps/server#readme).

With Compose: [`compose.yaml`](https://github.com/nda111/bibcat/blob/main/server/compose.yaml). To keep the data, or the
database alone, in a folder of your own: [DOCKER.md](https://github.com/nda111/bibcat/blob/main/server/DOCKER.md).

## Tags

- `latest`: the newest release.
- `1.0.0` and so on: each release, for when you'd rather update by hand.

Both for `linux/amd64` and `linux/arm64`.

## In the image

- Everything the server keeps is in **`/data`** (a volume): the SQLite database, the dashboard's files and
  `config.toml`. A new image keeps it; the database is brought up to date on start, a copy kept first.
- It runs as the user **`bibcat` (uid 10001)**, not root. A folder of yours as `/data` must be theirs:
  `chown -R 10001:10001 <folder>`.
- A **health check** asks the server every 30 seconds (`docker ps`: `healthy`).
- **Publish the port on this computer only** (`-p 127.0.0.1:...`): this computer's browser and a proxy on it reach
  the server through Docker's network, which the image lets set it up and whose `X-Forwarded-For` it believes.
- Port **8090**. Settings by environment: `BIBCAT_SETUP_FROM`, `BIBCAT_ADMIN_FROM`, `BIBCAT_TRUSTED_PROXIES`,
  `BIBCAT_DASHBOARD` (see the [guide](https://github.com/nda111/bibcat/tree/main/apps/server#settings)).

## Update

```sh
docker pull nda111/bibcat-server:latest
docker rm -f bibcat
docker run -d --name bibcat --restart unless-stopped -p 127.0.0.1:8090:8090 -v bibcat-data:/data nda111/bibcat-server:latest
```

(With Compose: `docker compose pull && docker compose up -d`.)

## Back up and restore

Download a copy from the admin page. To restore it, with the container stopped and the copy in the current folder as
`bibcat-backup.db` (the file must belong to uid 10001):

```sh
docker run --rm -v bibcat-data:/data -v "$PWD":/backup alpine sh -c \
  'cp /backup/bibcat-backup.db /data/bibcat.db && rm -f /data/bibcat.db-wal /data/bibcat.db-shm && chown -R 10001:10001 /data'
```

## Locked out

`docker exec -it bibcat bibcat-server reset-password USERNAME`; more in the
[guide](https://github.com/nda111/bibcat/tree/main/apps/server#locked-out-or-starting-over).

Source and licence (AGPL-3.0): <https://github.com/nda111/bibcat>
