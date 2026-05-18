# selfhost.family — Family Stack

One opinionated self-hosted bundle that replaces iCloud+, Google One,
Dropbox Family, 1Password Families, Plex, and Audible — on a €5/mo
Hetzner CX22 + €3.50/mo Hetzner Storage Box.

Visit [selfhost.family](https://selfhost.family) for the full pitch
and articles.

---

## What's in the box

| App | Replaces | URL after setup |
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

---

## What you'll need

- **A Hetzner Cloud account** — buy a **CX22** server (2 vCPU · 4 GB RAM ·
  40 GB SSD · €4.51/mo). For families >4 people or heavy Jellyfin
  transcoding, consider **CX32** (€7.51/mo, 8 GB RAM).
- **A Hetzner Storage Box** — for off-site encrypted backups
  (€3.50/mo for 1 TB). Same Hetzner account.
- **A domain you control** — any registrar works. We use Cloudflare for
  DNS in our examples, but it's not required.
- **~30 minutes** for the first deploy.

Estimated monthly cost: **~€8/mo** all-in.

---

## Quickstart

> Full step-by-step is in [`docs/01-fresh-install.md`](./docs/01-fresh-install.md).

```bash
# 1. SSH into your fresh CX22.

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

## Tailscale — for accessing your stack from outside the house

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
docker compose run --rm backup backup

# List backups in Hetzner Storage Box
docker compose run --rm backup restic snapshots

# Restore drill (do this once before you need it)
docker compose run --rm backup restic restore latest --target /restore-test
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

| Family | RAM headroom | Suggested |
|---|---|---|
| 2–4 people, photo library <200 GB, no 4K transcoding | OK on CX22 (4 GB) | **CX22 · €4.51/mo** |
| Heavy photo libraries, 4K transcoding, >5 family members | Tight on CX22 | **CX32 · €7.51/mo (8 GB)** |
| Multiple concurrent transcodes or RAW photo libraries | | **CPX31 · €13/mo (4 vCPU, 8 GB)** |

For very large photo libraries, attach a [Hetzner Volume](https://docs.hetzner.com/cloud/volumes/overview)
(€0.044/GB/mo, ext4) and bind-mount it at `./media/`.

---

## Help & troubleshooting

- [`docs/01-fresh-install.md`](./docs/01-fresh-install.md) — full walkthrough from `hcloud server create` to first photo upload.
- [`docs/02-domain-dns.md`](./docs/02-domain-dns.md) — DNS records, Tailscale, Cloudflare-proxied vs DNS-only.
- [`docs/03-storage-box-backup.md`](./docs/03-storage-box-backup.md) — backup verification + restore drill.
- [`docs/04-google-photos-to-immich.md`](./docs/04-google-photos-to-immich.md) — bulk-migrate from Google Photos using `immich-go`.
- [`docs/05-troubleshooting.md`](./docs/05-troubleshooting.md) — port 53 conflicts on Debian, Nextcloud trusted-domains errors, Immich first-boot, Let's Encrypt rate limits, etc.

Stuck on something not in the docs? Open an issue:
[github.com/mdrzn/selfhost.family/issues](https://github.com/mdrzn/selfhost.family/issues)

---

## License

MIT — fork, adapt, share. If you make a meaningful improvement, a PR back
would be great but isn't required.

---

## Built by humans, on Hetzner.

This bundle is opinionated and curated by [selfhost.family](https://selfhost.family).
We don't earn affiliate revenue from Hetzner (their referral program closed
to new partners in 2026) — we recommend them because there's nothing else
this cheap in the EU.

If you want it done for you, [the €149 setup service](https://selfhost.family/#pricing) is on the site.
