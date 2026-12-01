# Fresh install — from zero to running family stack

Estimated time: **30–45 minutes**, most of which is waiting for image pulls.

## 1. Buy the server

Log into [console.hetzner.cloud](https://console.hetzner.cloud) and create
a new server:

- **Location:** the datacenter closest to your family (Falkenstein,
  Nuremberg, Helsinki, Ashburn for US).
- **Image:** Debian 12 (Bookworm) — what we test against.
- **Type:** **CX33** (4 vCPU, 8 GB RAM, 80 GB disk, €8.99/mo excluding VAT
  on 30 Nov 2026; often sold out). Any type with 8 GB RAM works.
- **SSH key:** add yours (don't use password auth — it's noisier than
  a tween's TikTok feed for SSH bots).
- **Cloud config (user data):** OPTIONAL — see "First-boot cloud-init"
  below for a head-start script.
- **IPv4 + IPv6:** both. Free.
- **Name:** `family-stack` or whatever you like.

Click **Create & Buy**. ~30 seconds later your box is up.

Note the IPv4 address (you'll need it for DNS in step 3).

## 2. Buy the Storage Box

Same Hetzner account: [robot.hetzner.com/storage](https://robot.hetzner.com/storage).
Order a **BX11** Storage Box (1 TB, €3.20/mo excluding VAT on 30 Nov 2026).
For libraries over ~500 GB, go BX21 (5 TB, €10.90/mo).

After purchase, in the Storage Box's settings, **enable SSH support**.
We'll add an SSH key in step 5.

## 3. Point your DNS at the server

At your registrar (Cloudflare/Porkbun/NameCheap/etc.), add:

```
*.family.example.com    A    <your-server's-public-IPv4>    TTL: 5 min
```

(Replace `family.example.com` with your actual domain.)

If your DNS host doesn't allow wildcards, add eight A records:
`home`, `photos`, `files`, `passwords`, `media`, `books`, `dns`, `status`
— all pointing at the same IP.

**Using Cloudflare?** Turn the orange-cloud proxy **OFF (grey cloud)**
for these records. Caddy needs to talk directly to Let's Encrypt; the
proxy interferes. You can turn the proxy back on later for non-Caddy
domains.

## 4. SSH in and install Docker

```bash
ssh root@<your-server-ip>

# Update + minimal tools
apt update && apt upgrade -y
apt install -y curl git ca-certificates ufw

# Docker (official one-liner)
curl -fsSL https://get.docker.com | sh
systemctl enable --now docker

# Optional: a non-root user (recommended). Replace 'family' with your name.
adduser --disabled-password --gecos "" family
usermod -aG docker,sudo family
mkdir -p /home/family/.ssh
cp ~/.ssh/authorized_keys /home/family/.ssh/
chown -R family:family /home/family/.ssh
chmod 700 /home/family/.ssh
chmod 600 /home/family/.ssh/authorized_keys
```

Now log out and log back in as `family` (or stay as root if you prefer — your call).

### Firewall

```bash
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp       # SSH
ufw allow 80/tcp       # HTTP (Let's Encrypt challenge)
ufw allow 443/tcp      # HTTPS
ufw allow 53/udp       # DNS (AdGuard Home)
ufw allow 53/tcp       # DNS (AdGuard Home)
ufw --force enable
ufw status
```

### Disable systemd-resolved's port-53 stub (Debian 12)

AdGuard Home needs port 53. systemd-resolved listens there by default.

```bash
# Disable the stub listener but keep the resolver itself working.
mkdir -p /etc/systemd/resolved.conf.d
cat > /etc/systemd/resolved.conf.d/no-stub.conf <<EOF
[Resolve]
DNSStubListener=no
EOF
# Make /etc/resolv.conf point at a real DNS until AdGuard takes over.
ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf
systemctl restart systemd-resolved
```

## 5. Clone the bundle and configure

```bash
sudo mkdir -p /opt/family-stack
sudo chown $USER:$USER /opt/family-stack
git clone https://github.com/mdrzn/selfhost.family /opt/family-stack
cd /opt/family-stack

cp .env.example .env
$EDITOR .env
```

Fill in (at minimum):
- `DOMAIN` — your family domain
- `ACME_EMAIL` — your email (Let's Encrypt expiry notifications)
- `HETZNER_STORAGE_HOST` — from the Storage Box overview
- `HETZNER_STORAGE_USER` — from the Storage Box overview
- `TZ` — your timezone (e.g., `Europe/Rome`, `America/New_York`)

Leave all the password/token fields blank. `setup.sh` will generate them.

## 6. Run setup

```bash
./setup.sh
```

It will:
1. Check prerequisites (docker, openssl, ssh-keygen).
2. Generate strong random passwords for all blank slots in `.env`.
3. Create `./data/`, `./media/`, etc.
4. Generate an SSH key and **print its public key** — copy that to your
   Storage Box's SSH key list ([robot.hetzner.com/storage](https://robot.hetzner.com/storage)
   → your box → Settings → "SSH support" → add public key).
5. Initialize the encrypted restic repo on the Storage Box.
6. `docker compose pull` (~5 min on a clean box).
7. `docker compose up -d`.
8. Print URLs.

## 7. First-visit setup for each app

Now visit `https://home.YOURDOMAIN` — you'll see the family dashboard.
First hits may take ~30 seconds (Caddy is provisioning certs).

For each app:

- **AdGuard Home** — `http://<server-ip>:3001` once (the setup wizard
  port). Set an admin password, save. After that, use
  `https://dns.YOURDOMAIN`.
- **Immich** — `https://photos.YOURDOMAIN`. Create your admin account
  first. Then invite family members.
- **Vaultwarden** — `https://passwords.YOURDOMAIN`. Click "Create Account".
- **Nextcloud** — `https://files.YOURDOMAIN`. Log in with
  `NEXTCLOUD_ADMIN_USER` + `NEXTCLOUD_ADMIN_PASSWORD` from your `.env`.
- **Jellyfin** — `https://media.YOURDOMAIN`. Setup wizard runs once.
- **Audiobookshelf** — `https://books.YOURDOMAIN`. Setup wizard, then
  point it at `/audiobooks` and `/podcasts` library paths.

## 8. Install Tailscale on the host

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Open the URL it prints, authenticate. Done. Your phone (with Tailscale
installed) can now reach `https://photos.YOURDOMAIN` from anywhere.

## 9. Verify backups

Don't wait until 03:00 — run a manual backup now:

```bash
docker compose exec backup backup
```

Then verify the snapshot landed:

```bash
docker compose run --rm backup snapshots
```

And do a partial restore-drill (recommended before you trust it with
your family memories):

```bash
docker compose run --rm -v "$PWD/restore-test:/restore-test" \
  backup restore latest --target /restore-test \
  --include /source/data/vaultwarden
```

If that completes without errors and you see your Vaultwarden data
in `./backup/restore-test/`, your backups work.

## First-boot cloud-init (optional shortcut)

To skip steps 4 (Docker install + firewall) on creation, paste this
into Hetzner's "Cloud config" field when creating the server:

```yaml
#cloud-config
package_update: true
package_upgrade: true
packages:
  - curl
  - git
  - ca-certificates
  - ufw
runcmd:
  - curl -fsSL https://get.docker.com | sh
  - systemctl enable --now docker
  - ufw default deny incoming
  - ufw default allow outgoing
  - ufw allow 22/tcp
  - ufw allow 80/tcp
  - ufw allow 443/tcp
  - ufw allow 53/tcp
  - ufw allow 53/udp
  - ufw --force enable
  - mkdir -p /etc/systemd/resolved.conf.d
  - printf '[Resolve]\nDNSStubListener=no\n' > /etc/systemd/resolved.conf.d/no-stub.conf
  - ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf
  - systemctl restart systemd-resolved
```

The Hetzner Kit (€49) ships a more elaborate cloud-init that also
clones this repo and primes `.env`.
