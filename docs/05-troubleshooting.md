# Troubleshooting

## "It says my certificate is not trusted" / Caddy can't issue certs

**Symptoms:** Browser shows TLS warning. `docker compose logs caddy`
shows errors about ACME challenges failing.

**Most common cause:** DNS isn't propagated yet, or Cloudflare proxy
is ON (it must be DNS-only for ACME HTTP-01 challenges to work).

```bash
# Check DNS propagation
dig +short photos.YOURDOMAIN
# Should return your server's IP.

# Check Caddy logs
docker compose logs --tail 100 caddy

# If you hit Let's Encrypt's rate limit (5 failures/hour, 50 certs/week):
# Wait it out OR switch Caddy to use Let's Encrypt staging temporarily.
```

If you blew through Let's Encrypt's rate limit while debugging, edit
the Caddyfile to add:

```caddy
{
    acme_ca https://acme-staging-v02.api.letsencrypt.org/directory
}
```

at the very top. Restart Caddy, verify the dance works (browsers will
show invalid cert but Caddy will succeed). Then remove that line and
restart again to get real certs.

## "Address already in use" on port 53 (AdGuard Home won't start)

Debian's systemd-resolved listens on 53 by default. The
[`docs/01-fresh-install.md`](./01-fresh-install.md) step handles
this. Double-check:

```bash
ss -tulpn | grep ':53'
# Should show docker-proxy (AdGuard's container) and nothing else.

# If you see systemd-resolved still bound to 53:
cat /etc/systemd/resolved.conf.d/no-stub.conf
# Should contain DNSStubListener=no
systemctl restart systemd-resolved
```

## Nextcloud says "Access through untrusted domain"

You missed setting `NEXTCLOUD_TRUSTED_DOMAINS` in `.env`, OR you're
visiting a hostname that wasn't anticipated.

Fix temporarily inside the container:

```bash
docker compose exec --user www-data nextcloud \
  php occ config:system:set trusted_domains 1 --value=files.YOURDOMAIN
```

Then set the right value in `.env` and `docker compose up -d` to
make it permanent.

## Immich is slow / running out of memory

A server with 4 GB of RAM is tight when `immich-machine-learning` is doing
face/object recognition on a backlog of photos.

**During a bulk migration**, stop ML temporarily:

```bash
docker compose stop immich-machine-learning
# Run your upload (immich-go etc.)
docker compose start immich-machine-learning
# ML catches up overnight.
```

**Long-term**: use a server with 8 GB of RAM, such as a CX33, if you have
a heavy library or a big family. Resize a Hetzner CX in place via the panel —
no reinstall needed.

## A docker volume filled up the disk

Check what's eating space:

```bash
du -sh ./data/*
docker system df
```

Common culprits:
- `data/nextcloud/db` if Nextcloud's binlog isn't being purged
- `data/immich/library` (this is your photos — expected to be big)
- Docker's own logs

Truncate Docker logs (run as root):

```bash
truncate -s 0 /var/lib/docker/containers/*/*-json.log
```

Add log rotation in `/etc/docker/daemon.json`:

```json
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "10m", "max-file": "3" }
}
```

Then restart Docker: `systemctl restart docker`.

## Backup container can't connect to Storage Box

```bash
docker compose logs backup
# Look for "Permission denied (publickey)" or "Connection refused".
```

Common fixes:

```bash
# Verify SSH key is mounted into the container:
docker compose exec backup ls -la /root/.ssh/

# Try SSH manually from the host (using the same key):
ssh -i backup/ssh/id_ed25519 -p 23 \
  $HETZNER_STORAGE_USER@$HETZNER_STORAGE_HOST ls
# If this fails, the key isn't in your Storage Box's authorized keys yet.
```

Verify the public key (`backup/ssh/id_ed25519.pub`) is in the Storage
Box's SSH key list at [robot.hetzner.com/storage](https://robot.hetzner.com/storage).

## Email password resets aren't being sent (Vaultwarden)

`SMTP_*` env vars in `.env` are blank or wrong. Vaultwarden gracefully
falls back to "no email" mode without errors — check logs:

```bash
docker compose logs vaultwarden | grep -i smtp
```

Test from the host:

```bash
docker compose exec vaultwarden /vaultwarden --version
# Just to confirm container is up. Then trigger a password reset and watch logs.
```

## A subdomain returns "no such site" / 404 from Caddy

You either:
- Forgot to add the DNS record for that subdomain (check `dig +short
  newapp.YOURDOMAIN`).
- Didn't add a block for it in `caddy/Caddyfile`.
- Forgot to `docker compose restart caddy` after editing.

## Tailscale gives me a private IP, but I can't reach the stack

Make sure Tailscale is on BOTH the server (host install) AND the
client device (phone/laptop). And that both are logged into the same
Tailnet (check [admin panel](https://login.tailscale.com/admin/machines)).

Also: Tailscale uses IPv6 by default. Some carrier networks block
IPv6. Try toggling Tailscale's IPv4-only mode on the client.

## Where's my data?

Everything family-related is under:

- `./data/` — app databases, configs, photo library, etc.
- `./media/` — Jellyfin movies/TV (mount a Volume here if growing).
- `./audiobooks/`, `./podcasts/` — Audiobookshelf libraries.

To physically move the whole stack to a new server: copy these dirs +
`.env` + the bundle code, then `docker compose up -d` on the new
host. No re-install needed.
