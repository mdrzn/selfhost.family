# <a href="https://github.com/mdrzn/selfhost.family/releases"><img align="right" height="20" src="https://shieldcn.dev/github/downloads-all/mdrzn/selfhost.family.svg?split=true&amp;label=downloads" alt="Release downloads"></a> <a href="README.it.md" title="Italiano"><img align="right" width="22" height="22" src="https://github.githubassets.com/images/icons/emoji/unicode/1f1ee-1f1f9.png?v8" alt="IT"></a><a href="README.md" title="English"><img align="right" width="22" height="22" src="https://github.githubassets.com/images/icons/emoji/unicode/1f1ec-1f1e7.png?v8" alt="EN"></a>&nbsp; selfhost.family — Family Stack

Your family's photos, files and passwords on a server you control, with an
encrypted backup every night. Google Photos, Drive, a password manager,
a movie server, audiobooks and ad blocking, all open source.

Visit [selfhost.family](https://selfhost.family) for the overview.

---

## Install in three steps, no command line

> **Status:** the browser setup is new (December 2026) and has not yet been
> run end to end on a real server. Please report anything that breaks.

1. **Create the server.** In the [Hetzner Console](https://console.hetzner.com),
   add a server: Ubuntu 24.04, type **CX33** (4 vCPU, 8 GB RAM; if it's sold
   out, pick any type with 8 GB RAM). In the **Cloud config** box paste one line:

   ```
   #include https://selfhost.family/install
   ```

2. **Open the setup page.** After about 5 minutes, open `http://<server IP>`
   in your browser and follow the steps: claim the server, connect a Hetzner
   Storage Box for backups, connect Tailscale, install. The install takes
   5 to 15 minutes.

3. **Add each phone.** Install Tailscale and Immich, sign in, and turn on
   photo backup.

No domain and no DNS: the apps are published only to your family's devices
through [Tailscale](https://tailscale.com) (free for up to 6 people).

### What the installer does

The line above makes [cloud-init](https://cloud-init.io) fetch
[`setup/cloud-init.yaml`](./setup/cloud-init.yaml) on first boot. Read it, and
the two scripts it runs, before you trust it:

- [`setup/cloud-init.yaml`](./setup/cloud-init.yaml) installs Docker,
  Tailscale and a few tools, then downloads this repository to `/opt/family-stack`.
- [`setup/bootstrap.sh`](./setup/bootstrap.sh) closes the firewall except SSH
  and the setup page, and starts the setup on `https://<server IP>` with a
  Let's Encrypt certificate for the IP address.
- [`setup/wizard.py`](./setup/wizard.py) is the setup page itself (Python
  standard library only). It writes `.env`, starts the apps, publishes them
  with `tailscale serve`, creates the admin accounts and initialises the
  encrypted backup.

**Security notes**

- The first person to open the setup page can claim the server, and only
  during the first 3 hours after it boots. Open it right after you create the server.
- Passwords typed into the setup page travel over HTTPS. The Storage Box
  password is used once to install a backup key and is not stored.
- When setup is done, the page closes ports 80 and 443. Only SSH stays open
  to the internet; the apps are reachable only through Tailscale.

### What it costs

Checked on 30 Nov 2026, prices excluding VAT:

| | Monthly |
|---|---|
| Hetzner CX33 server (often sold out) | €8.99 |
| Hetzner Storage Box, 1 TB, for backups | €3.20 |
| Tailscale Personal, up to 6 people | free |
| Domain | not needed |

---

## What's in the box

| App | Replaces | Address after setup |
|---|---|---|
| **Homepage** | (the missing dashboard) | `home.YOURDOMAIN` |
| **Immich** | Google Photos · iCloud Photos | `photos.YOURDOMAIN` |
| **Vaultwarden** | 1Password Family · iCloud Keychain | `passwords.YOURDOMAIN` |
| **Nextcloud** | Drive · Dropbox · iCloud Drive · Calendar · Contacts | `files.YOURDOMAIN` |
| **Jellyfin** | Plex · Apple TV+ libraries | `media.YOURDOMAIN` |
| **Audiobookshelf** | Audible | `books.YOURDOMAIN` |
| **AdGuard Home** | (no SaaS equivalent — DNS adblock + parental controls) | `dns.YOURDOMAIN` |
| **Tailscale** | (no SaaS equivalent — mesh VPN) | host-installed |
| **Uptime Kuma** | (service monitoring) | `status.YOURDOMAIN` |
| **Diun** | (update notifications) | (background) |
| **Caddy** | (auto-TLS reverse proxy) | (background) |
| **restic** | (encrypted off-site backup → Hetzner Storage Box) | (background) |

### Optional add-on: media acquisition stack

If you want Jellyfin to be a *true* Netflix replacement (family searches a
show, it appears in their library), there's an opt-in add-on:

| App | Replaces | URL after setup |
|---|---|---|
| **Seerr** (formerly Jellyseerr) | Netflix's "what should I watch?" search UI | `requests.YOURDOMAIN` |
| **Sonarr** + **Radarr** | (the part of Netflix where they pick what's in the library) | Tailscale only |
| **Prowlarr** | indexer manager | Tailscale only |
| **qBittorrent** + **Gluetun** | download client behind a VPN | local-only |
| **Bazarr** | automatic subtitles | `subtitles.YOURDOMAIN` |

Run with: `docker compose -f docker-compose.yml -f docker-compose.media.yml up -d`

Full setup + legal nuance: [`docs/06-media-stack.md`](./docs/06-media-stack.md).

---

---

## Manual setup with your own domain

Prefer your own domain and public HTTPS addresses (`photos.yourdomain.com`)?
The original command-line setup still works. It runs Caddy with Let's Encrypt
on your subdomains.

### What you'll need

- **A Hetzner server** with 8 GB RAM, for example a **CX33**.
- **A Hetzner Storage Box** for off-site encrypted backups.
- **A domain you control.** Any registrar works.
- **About 30 minutes** and comfort with SSH.

### Steps

> Full step-by-step is in [`docs/01-fresh-install.md`](./docs/01-fresh-install.md).

```bash
# 1. SSH into your fresh server.

# 2. Clone this repo.
git clone https://github.com/mdrzn/selfhost.family /opt/family-stack
cd /opt/family-stack

# 3. Configure.
cp .env.example .env
$EDITOR .env
#   At minimum, set:
#     DOMAIN=family.example.com
#     ACME_EMAIL=you@example.com
#     HETZNER_STORAGE_HOST=uXXXXX.your-storagebox.de
#     HETZNER_STORAGE_USER=uXXXXX
#   Leave password fields blank — setup.sh generates strong values.

# 4. Run setup (idempotent — re-runnable safely).
./setup.sh
#   You'll be shown an SSH public key to paste into your Hetzner
#   Storage Box's "SSH support" panel, then it'll initialize the
#   encrypted backup repo and start the stack.

# 5. Point your DNS at this server.
#    Easiest: one wildcard A record  *.family.example.com → <server-ip>
#    Otherwise: A records for home, photos, files, passwords, media,
#               books, dns, status — all → <server-ip>

# 6. Done. Visit https://home.family.example.com.
```

Caddy provisions Let's Encrypt certs automatically on first hit
(takes ~30 seconds per subdomain — be patient).

---

## DNS setup — the short version

The fastest path: add **one wildcard A record** at your registrar/DNS host:

```
*.family.example.com    A    <your-server's-public-IP>    (TTL: 5min)
```

Cloudflare, Porkbun, NameCheap, all let you do this. Some providers
disallow wildcards on apex domains — in that case, add the eight
individual records (`home`, `photos`, `files`, `passwords`, `media`,
`books`, `dns`, `status`).

Once propagation lands (often <60s, occasionally up to 24h), visit
`https://home.YOURDOMAIN`. The first hit triggers Caddy to mint
Let's Encrypt certs.

---

## Tailscale with the manual setup

Tailscale is NOT in the docker-compose because mesh VPN works best
host-installed. After setup runs:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Visit the URL it prints to authenticate the box to your Tailnet. Now
your phone (with Tailscale installed) can hit `https://photos.YOURDOMAIN`
from anywhere — even when your home internet is down and DNS
points to a private IP.

Optional: with Tailscale's [MagicDNS + HTTPS](https://tailscale.com/kb/1153/enabling-https/)
you don't even need a public domain — `https://family-stack` works
from any device in your Tailnet.

---

## Day-to-day commands

```bash
# Show what's running
docker compose ps

# Logs (live tail)
docker compose logs -f immich-server          # one service
docker compose logs -f                        # all services

# Update images (Diun will tell you when they're available)
docker compose pull && docker compose up -d

# Restart a single service
docker compose restart nextcloud

# Run an on-demand backup right now (don't wait for 03:00 cron)
docker compose exec backup backup

# List backups in Hetzner Storage Box
docker compose run --rm backup snapshots

# Restore drill (do this once before you need it)
docker compose run --rm -v "$PWD/restore-test:/restore-test" backup restore latest --target /restore-test
```

---

## Backup & restore — the part most guides skip

The `backup` container runs `restic` nightly at 03:00 and ships an
encrypted snapshot to your Hetzner Storage Box. Retention: 7 daily +
4 weekly + 6 monthly snapshots, auto-pruned.

Your data is encrypted client-side with `RESTIC_PASSWORD` (in `.env`).
**Lose that password, lose the backups.** Save it to your password
manager AND somewhere offline (paper in a drawer is fine).

Full restore drill: [`docs/03-storage-box-backup.md`](./docs/03-storage-box-backup.md).

---

## Updating apps

We deliberately don't auto-update — that's the kind of thing that
breaks at 6am on a Saturday when grandma can't see the baby photos.

Instead, **Diun** watches all your container images and notifies
you (Telegram, or check `docker compose logs diun`) when updates are
available. You decide when to apply them:

```bash
cd /opt/family-stack
docker compose pull
docker compose up -d
```

Major-version updates (especially Nextcloud and Immich) can have
breaking changes. Read release notes before pulling.

---

## What's NOT included

Some things on purpose:

- **Email server.** Running your own SMTP is a deliverability nightmare
  (IP reputation, DKIM/DMARC, spam blocklists). Use Fastmail, Proton,
  or your current provider.
- **A separate notes app.** Nextcloud Notes covers it.
- **Auto-updates.** See above — Diun notifies, you decide.
- **A "starter / pro / max" tier menu.** This is the bundle, period.
  If you need something else, fork and add it.

---

## Hardware sizing

The whole stack needs about 8 GB of RAM; Immich's face recognition is the
hungriest part. A **CX33** (4 vCPU, 8 GB RAM, 80 GB disk, €8.99/mo excluding
VAT on 30 Nov 2026) is the reference machine.

The 80 GB disk holds the system, the apps and a modest photo library. For a
larger library, attach a [Hetzner Volume](https://docs.hetzner.com/cloud/volumes/overview)
(priced per GB) and bind-mount it at `./data/immich/library` and `./media/`.

---

## Help & troubleshooting

- [`docs/01-fresh-install.md`](./docs/01-fresh-install.md) — full walkthrough from `hcloud server create` to first photo upload.
- [`docs/02-domain-dns.md`](./docs/02-domain-dns.md) — DNS records, Tailscale, Cloudflare-proxied vs DNS-only.
- [`docs/03-storage-box-backup.md`](./docs/03-storage-box-backup.md) — backup verification + restore drill.
- [`docs/04-google-photos-to-immich.md`](./docs/04-google-photos-to-immich.md) — bulk-migrate from Google Photos using `immich-go`.
- [`docs/05-troubleshooting.md`](./docs/05-troubleshooting.md) — port 53 conflicts on Debian, Nextcloud trusted-domains errors, Immich first-boot, Let's Encrypt rate limits, etc.
- [`docs/06-media-stack.md`](./docs/06-media-stack.md) — optional Sonarr/Radarr/Seerr/qBittorrent/Gluetun add-on for making Jellyfin a real Netflix replacement.

Stuck on something not in the docs? Open an issue:
[github.com/mdrzn/selfhost.family/issues](https://github.com/mdrzn/selfhost.family/issues)

---

## License

AGPL-3.0-or-later — fork, adapt, share. If you run a modified version for
others, share your changes under the same license; a PR back is always welcome.

---

## Built by humans, on Hetzner

This bundle is opinionated and curated by [selfhost.family](https://selfhost.family).
We earn nothing from Hetzner. The setup isn't tied to it either: the stack
runs on any Ubuntu server with Docker, and the backup restores anywhere.
