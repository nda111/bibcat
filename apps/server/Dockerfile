# bibcat server, as an image: docker build -t bibcat-server apps/server
#   docker run -d -p 127.0.0.1:8090:8090 -v bibcat-data:/data bibcat-server
# Published for amd64 and arm64 (python tools/release.py docker --push). Everything it keeps (the database, the
# dashboard's files, config.toml) is in /data, a volume of its own: a new image keeps it. It runs as an ordinary user
# (bibcat, uid 10001), never root, and says whether it answers (docker ps: healthy).
FROM python:3.12-slim

ARG VERSION=dev
LABEL org.opencontainers.image.title="bibcat server" \
      org.opencontainers.image.description="Your own bibcat server: your reference library and its PDFs in step across browsers, with accounts" \
      org.opencontainers.image.source="https://github.com/nda111/bibcat" \
      org.opencontainers.image.documentation="https://github.com/nda111/bibcat/tree/main/apps/server#readme" \
      org.opencontainers.image.licenses="AGPL-3.0-only" \
      org.opencontainers.image.version="$VERSION"

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /app
COPY pyproject.toml README.md ./
COPY bibcat_server ./bibcat_server
RUN pip install . \
 && useradd --uid 10001 --user-group --create-home --home-dir /home/bibcat bibcat \
 && mkdir /data && chown bibcat:bibcat /data \
 && rm -rf /app/bibcat_server /app/build

USER bibcat
ENV BIBCAT_DATA=/data BIBCAT_HOST=0.0.0.0 BIBCAT_PORT=8090
# (from inside the container, the browser and a proxy on the same computer come through Docker's network (172.16/12),
# not as 127.0.0.1: let them set the server up, and believe the proxy's X-Forwarded-For. Safe while the port is
# published on this computer only (-p 127.0.0.1:8090:8090), as the README says)
ENV BIBCAT_SETUP_FROM=127.0.0.1/32,::1/128,172.16.0.0/12 BIBCAT_TRUSTED_PROXIES=127.0.0.1/32,::1/128,172.16.0.0/12
EXPOSE 8090
VOLUME /data
# (healthy: it answers on its port, from inside the container; curl isn't in the image, Python is)
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('BIBCAT_PORT', '8090')}/api/server\", timeout=4)"]
CMD ["bibcat-server"]
