# Changelog

## 0.1.0

- First version, from the tabcat server: accounts, two-step sign-in, an admin page, backups, and sync of the library between browsers.
- PDFs attached to references are kept per account (`/api/files`).
- The CSW Studio family's apps on the same computer listed at `/.well-known/csw-studio.json` (each server writes itself into `~/.csw-studio/apps/`), with the address it's seen at from outside: `--public-url`, or Tailscale's serve at any port.
