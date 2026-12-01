# Optional media acquisition stack

The core bundle ships **Jellyfin** as a media player — but doesn't include
the tools to *acquire* media. This optional add-on stack does that: family
members request shows and movies through a Netflix-like UI, and they appear
in Jellyfin within minutes.

**Time to set up:** 30–60 minutes (mostly waiting for indexer registration).
**Operating cost:** €0 to ~€5/mo (VPN, optional).

---

## ⚠️ The legal nuance you need to read first

This stack uses torrent indexers and download clients. In most jurisdictions,
downloading copyrighted material you don't own is illegal. **You are
responsible for your usage in your country.**

What this stack legitimately enables:

- **Public-domain media** — books, films, audio from
  [Librivox](https://librivox.org), [Internet Archive](https://archive.org),
  [Project Gutenberg](https://gutenberg.org), etc.
- **Your own owned content** — DVDs, Blu-rays, music CDs ripped to digital
  for playback in your house (legal in most places under "format shifting"
  doctrine).
- **Creative Commons / permissively-licensed content** — there's a lot.
- **Recovering content you legitimately own digitally but lost access to** —
  e.g., a game you bought that's been delisted, a movie that left the
  streaming platform you paid for.

What it does *not* legitimize:

- Downloading content you haven't paid for and don't own.
- Sharing content via the torrent client (seeding).

**The VPN container included in the stack is for privacy hygiene, not a
get-out-of-jail-free card.** It protects against ISP snooping and DMCA-style
notices, but doesn't change what's lawful. If your jurisdiction prosecutes
torrent users, a VPN reduces the probability of being noticed; it doesn't
make the underlying activity legal.

If you want a strictly legal-only experience: use this stack to manage your
DVD rips and public-domain content. That's a real, valuable use case.

---

## What's in the stack

| Service | Role | URL after setup |
|---|---|---|
| **Gluetun** | VPN container — qBittorrent runs inside it for kill-switch protection | (no UI) |
| **qBittorrent** | Actual download client | `localhost:8080` (or via Tailscale only — don't expose publicly) |
| **Prowlarr** | Manages your indexers (search sources) | `indexers.YOURDOMAIN` |
| **Sonarr** | TV-show automation — "monitor this show, grab new episodes" | `tv.YOURDOMAIN` |
| **Radarr** | Movie automation | `movies.YOURDOMAIN` |
| **Jellyseerr** | Family-facing request UI (looks like Netflix search) | `requests.YOURDOMAIN` |
| **Bazarr** | Automatic subtitle download in your language | `subtitles.YOURDOMAIN` |

---

## Setup

### 1. Pick a VPN provider

For Gluetun, you need a VPN account. Recommended options for selfhosters:

| Provider | Cost | Notes |
|---|---|---|
| **Mullvad** | €5/mo, flat | No-logs, port-forwarding via WireGuard, EU-based |
| **ProtonVPN** | €5–10/mo | Same parent as ProtonMail, well-audited, port-forwarding on paid tiers |
| **AirVPN** | €4/mo | OpenVPN, port-forwarding, strong tradition with self-hosters |
| **PIA** | €3/mo | Cheap, US-based, port-forwarding |

You can skip the VPN if you accept the risk, but you'd then need to set
`network_mode: "bridge"` on qbittorrent and remove the `depends_on` —
not recommended.

### 2. Fill in `.env`

Add these to your `.env`:

```bash
VPN_PROVIDER=mullvad
VPN_TYPE=wireguard
VPN_WIREGUARD_PRIVATE_KEY=<from your Mullvad account>
VPN_WIREGUARD_ADDRESSES=10.x.x.x/32
VPN_COUNTRIES=Netherlands,Germany,Switzerland
```

For ProtonVPN / others, see the
[Gluetun wiki for your provider](https://github.com/qdm12/gluetun-wiki/tree/main/setup/providers).

### 3. Start the stack

```bash
cd /opt/family-stack
docker compose -f docker-compose.yml -f docker-compose.media.yml up -d
```

This brings up the new containers alongside everything else.

### 4. Wire up Caddy routes

```bash
# In your Caddyfile, append:
import Caddyfile.media

# Then:
docker compose restart caddy
```

Caddy will provision Let's Encrypt certs for `requests.YOURDOMAIN`,
`tv.YOURDOMAIN`, `movies.YOURDOMAIN`, `indexers.YOURDOMAIN`,
`subtitles.YOURDOMAIN`. Don't add `downloads.YOURDOMAIN` (qBittorrent)
— access that via Tailscale only.

### 5. Initial config (one-time, ~20 minutes)

The configuration order matters:

1. **Prowlarr** — add free public indexers (1337x, ThePirateBay, RARBG mirrors,
   etc.). [TRaSH-Guides has a curated list](https://trash-guides.info/Prowlarr/Prowlarr-setup-free-indexers/).
2. **qBittorrent** — verify it's reachable at `localhost:8080`. Initial
   password is in `docker compose logs qbittorrent`. Set categories
   for "tv-sonarr" and "movies-radarr".
3. **Sonarr** — add qBittorrent as the download client, add Prowlarr
   as the indexer source, set the root folder to `/tv`.
4. **Radarr** — same as Sonarr but with `/movies`.
5. **Jellyseerr** — add Sonarr + Radarr + Jellyfin as services. Family
   members log in with their Jellyfin credentials.

[TRaSH-Guides](https://trash-guides.info/) is the canonical reference for
configuring all of this. Their quality profile recommendations are gold
standard.

### 6. Tell the family

Send them one URL: `https://requests.YOURDOMAIN`. They log in with their
Jellyfin credentials, search like Netflix, click "Request", and watch
Jellyfin a few minutes later.

---

## How it actually flows

```
Mom on her phone:                                Server:
  https://requests.YOURDOMAIN
  ↓ search "Severance"
  ↓ click Request
                                                Jellyseerr → Sonarr
                                                Sonarr → Prowlarr → indexers
                                                Indexer returns torrent link
                                                Sonarr → qBittorrent (via VPN)
                                                qBittorrent downloads to /downloads
                                                Sonarr moves file to /tv/Severance/...
                                                Bazarr fetches subtitles
                                                Jellyfin auto-detects new file
  https://media.YOURDOMAIN
  ↓ Severance appears in "Recently Added"
```

The whole loop: 30 seconds (already-seeded popular content) to several hours
(rare or low-seeded content).

---

## Common gotchas

### qBittorrent says "no internet"

The VPN container isn't connecting. Check:

```bash
docker compose logs gluetun
```

Look for "successfully connected" or errors about credentials. Most common
issues: wrong WireGuard private key, expired account.

### Sonarr/Radarr can't reach qBittorrent

In Sonarr → Settings → Download Clients → add qBittorrent:
- Host: `gluetun` (not `qbittorrent` — because qbittorrent uses
  gluetun's network namespace)
- Port: `8080`
- Username/Password: from qBittorrent's initial setup

### "Indexer returned no results"

Some public indexers are flaky. Add 4–5 different ones in Prowlarr so the
failure of any one doesn't break searches.

### My ISP sent me a notice

Your VPN didn't catch one of the connections, or you forgot to start
Gluetun before qBittorrent. Verify:

```bash
docker compose exec qbittorrent curl -s https://am.i.mullvad.net/json
# Should show the VPN's IP and country, NOT your home IP
```

---

## What this doesn't replace

- **Live TV** (Hulu Live, YouTube TV equivalents) — not in scope.
- **Sports streaming with low latency** — torrents are always behind.
- **Family-shared accounts with kids' profiles** — Jellyfin handles
  per-user profiles, but you set those up in Jellyfin, not Jellyseerr.

---

## Disabling the stack

```bash
docker compose -f docker-compose.media.yml down
```

The core bundle keeps running. Re-enable any time.
